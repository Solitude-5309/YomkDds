#!/usr/bin/env bash
#
# scripts/build_fastdds_3.6.1.sh —— 从源码压缩包重建 thirdparty 三件套
#
# 功能：
#   以 $SRC_DIR（-d）中的 eProsima 官方发布压缩包（*.tar.gz，与压缩包同名的
#   目录已解压则跳过）为源，按 -o 指定的 thirdparty 风格根目录重建，产物按
#   编译器（族-版本）分代存放，不同编译器的产物并存互不覆盖：
#
#       <o>/<族>-<N>/Fast-DDS-<ver>/install/          foonathan_memory_vendor + fastcdr + fastdds
#       <o>/<族>-<N>/Fast-DDS-python-<ver>/install/   SWIG Python 绑定（需 swig 4.0.x + python3-dev）
#       <o>/<族>-<N>/Fast-DDS-Gen-<ver>/              fastddsgen.jar + scripts（Java 产物与编译器无关，随代归档便于打包）
#
#   编译产物布局与仓库 thirdparty/ 一致（多一层 <族>-<N>/ 代目录），把对应代
#   目录整体覆盖 thirdparty 即可切换基线。
#
# 联网契约：
#   源码包一律不联网下载（YomkDds 随仓库/发布提供，防版本错乱与网络不可用）——
#   -d 目录备齐 7 个压缩包后编译全程零联网（vendor 对 memory 源码的获取经
#   GIT_CONFIG_GLOBAL 重定向到本地文件仓）。
#   编译工具类允许经用户确认后联网安装：apt 依赖（check_env 询问）、gradle
#   发行版首次下载（build_gen 询问；~/.gradle 缓存后离线可用）。
#
# 用法：
#   ./scripts/build_fastdds_3.6.1.sh [--gcc N | --clang N] [-d DIR] [-o DIR] [-j N]
#
# 参数：
#   --gcc N        GCC 大版本号 9/10/11/12/13（C 编译器 gcc-N，C++ 编译器 g++-N），
#                  缺失时自动尝试 apt 安装（Ubuntu 22.04 默认源无 gcc-13，可用
#                  xPack 工具链软链到 PATH）；产物落 <o>/gcc-<N>/
#   --clang N      Clang 大版本号 11/12/13/14/15（clang-N / clang++-N），
#                  缺失时自动尝试 apt 安装；产物落 <o>/clang-<N>/
#   两族产物互并存：构建目录与日志落 <d>/build-<族>-<N>/，各代互不干扰
#   -d DIR         源码目录（内含官方发布压缩包；默认 <仓库根>/tmp/source_code，
#                  相对路径按仓库根解析）
#   -o DIR         thirdparty 风格输出根目录（默认 <仓库根>/thirdparty）
#   -j N           并行编译线程数（默认 nproc）
#   -h | --help    显示本帮助

set -e
set -o pipefail

# ========== 仓库定位 ==========
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# ========== 默认参数 ==========
COMPILER_FAMILY="gcc"
COMPILER_VER="11"
SRC_DIR="${REPO_ROOT}/tmp/source_code"
OUT_ROOT="${REPO_ROOT}/thirdparty"
JOBS="$(nproc)"

usage() { sed -n '2,31p' "${BASH_SOURCE[0]}"; exit 0; }

# ========== 参数解析 ==========
while [ $# -gt 0 ]; do
    case "$1" in
        --gcc)      COMPILER_FAMILY="gcc";   COMPILER_VER="$2"; shift 2 ;;
        --clang)    COMPILER_FAMILY="clang"; COMPILER_VER="$2"; shift 2 ;;
        -d)         SRC_DIR="$2"; shift 2 ;;
        -o)         OUT_ROOT="$2"; shift 2 ;;
        -j)         JOBS="$2"; shift 2 ;;
        -h|--help)  usage ;;
        *) echo "未知参数: $1"; usage ;;
    esac
done

# 编译器二进制名与代目录名（代目录 = 编译器族-版本，如 gcc-11 / clang-14）
case "${COMPILER_FAMILY}" in
    gcc)   CC_NAME="gcc-${COMPILER_VER}";   CXX_NAME="g++-${COMPILER_VER}" ;;
    clang) CC_NAME="clang-${COMPILER_VER}"; CXX_NAME="clang++-${COMPILER_VER}" ;;
    *) die "不支持的编译器族: ${COMPILER_FAMILY}" ;;
esac
GEN_NAME="${COMPILER_FAMILY}-${COMPILER_VER}"

# 相对路径按仓库根解析，避免受当前工作目录影响
case "${SRC_DIR}" in /*) ;; *) SRC_DIR="${REPO_ROOT}/${SRC_DIR}" ;; esac
case "${OUT_ROOT}" in /*) ;; *) OUT_ROOT="${REPO_ROOT}/${OUT_ROOT}" ;; esac

# ========== sudo 探测（root 时不加前缀，其余场景交给 sudo 自行提示密码） ==========
SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    SUDO="sudo"
fi

info() { echo "[INFO] $*"; }
warn() { echo "[WARN] $*"; }
die()  { echo "[ERROR] $*" >&2; exit 1; }

# ========== 压缩包解压 ==========
# 缺省：压缩包与解压目录同名对应（<dir>.tar.gz 解压出 <dir>/）
extract_pkg() {  # extract_pkg <目录名> [压缩包名（缺省=目录名）] [--rename <顶层目录重映射>]
    local name="$1"; shift
    local archive_name="${name}"
    local rename_from=""
    while [ $# -gt 0 ]; do
        case "$1" in
            --archive) archive_name="$2"; shift 2 ;;
            --rename)  rename_from="$2"; shift 2 ;;
            *) echo "未知 extract_pkg 参数: $1"; exit 2 ;;
        esac
    done
    local archive="${SRC_DIR}/${archive_name}.tar.gz"
    [ -e "${archive}" ] || die "缺少压缩包: ${archive}"
    if [ -d "${SRC_DIR}/${name}" ]; then
        info "源码已存在，跳过解压: ${name}"
    else
        info "解压 ${archive_name}.tar.gz ..."
        # --no-same-owner：解压产物归执行者（root/用户映射环境如 unshare -r 下
        # 保留属主会因 chown 失败而中断）；失败时清理半成品目录防下次误跳过
        local tar_opts=(--no-same-owner)
        [ -n "${rename_from}" ] && tar_opts+=(--transform "s|^${rename_from}|${name}|")
        tar xzf "${archive}" "${tar_opts[@]}" -C "${SRC_DIR}" \
            || { rm -rf "${SRC_DIR}/${name}"; die "解压失败: ${archive}"; }
        [ -d "${SRC_DIR}/${name}" ] || die "解压后未得到目录 ${SRC_DIR}/${name}（压缩包顶层名与包名不一致）"
    fi
}

# CMake 4.x 移除了对 <3.5 的策略兼容，老工程需放行
POLICY_MIN="-DCMAKE_POLICY_VERSION_MINIMUM=3.5"

# ========== 版本钉死（脚本名绑定 3.6.1 基线，依赖集配套不可混用） ==========
FASTDDS_VER="3.6.1"
FASTCDR_VER="2.3.5"
FOONATHAN_VER="1.4.1"
MEMORY_VER="1.4.1"  # eProsima/memory tag vendor-<同版本>（vendor 包 ExternalProject 的克隆源）
PYTHON_VER="2.6.1"
GEN_VER="4.3.0"
IDL_PARSER_VER="4.3.0"

# 关键路径：构建目录与产物均按编译器分代（build-<族>-<N> / <族>-<N>），互不覆盖
BUILD_ROOT="${SRC_DIR}/build-${GEN_NAME}"
DDS_INSTALL="${OUT_ROOT}/${GEN_NAME}/Fast-DDS-${FASTDDS_VER}/install"
PY_INSTALL="${OUT_ROOT}/${GEN_NAME}/Fast-DDS-python-${PYTHON_VER}/install"

# ========== 预检 1：源码压缩包齐全性 + 版本一致性（3.6.1 配套依赖集） ==========
# 压缩包名即版本声明；已解压目录再用源码内的版本声明复核
check_sources() {
    local problems=()
    local pkg
    for pkg in \
        "foonathan_memory_vendor-${FOONATHAN_VER}" \
        "memory-vendor-${MEMORY_VER}" \
        "Fast-CDR-${FASTCDR_VER}" \
        "Fast-DDS-${FASTDDS_VER}" \
        "Fast-DDS-python-${PYTHON_VER}" \
        "Fast-DDS-Gen-${GEN_VER}" \
        "IDL-Parser-${IDL_PARSER_VER}"; do
        [ -f "${SRC_DIR}/${pkg}.tar.gz" ] || problems+=("缺少压缩包: ${pkg}.tar.gz")
    done

    # 已解压目录的版本声明复核（未解压则跳过，届时由 extract_pkg 解压）
    local d="${SRC_DIR}"
    if [ -d "${d}/Fast-DDS-${FASTDDS_VER}" ] && \
        ! grep -q "project(fastdds VERSION \"${FASTDDS_VER}" "${d}/Fast-DDS-${FASTDDS_VER}/CMakeLists.txt" 2>/dev/null; then
        problems+=("Fast-DDS 源码目录存在但版本声明与 ${FASTDDS_VER} 不符")
    fi
    if [ -d "${d}/Fast-CDR-${FASTCDR_VER}" ] && \
        ! grep -q "project(fastcdr VERSION ${FASTCDR_VER}" "${d}/Fast-CDR-${FASTCDR_VER}/CMakeLists.txt" 2>/dev/null; then
        problems+=("Fast-CDR 源码目录存在但版本声明与 ${FASTCDR_VER} 不符")
    fi
    if [ -d "${d}/foonathan_memory_vendor-${FOONATHAN_VER}" ] && \
        ! grep -q "project(foonathan_memory_vendor VERSION \"${FOONATHAN_VER}\"" "${d}/foonathan_memory_vendor-${FOONATHAN_VER}/CMakeLists.txt" 2>/dev/null; then
        problems+=("foonathan_memory_vendor 源码目录存在但版本声明与 ${FOONATHAN_VER} 不符")
    fi
    if [ -d "${d}/Fast-DDS-python-${PYTHON_VER}" ] && \
        ! grep -q "project(fastdds_python VERSION ${PYTHON_VER}" "${d}/Fast-DDS-python-${PYTHON_VER}/fastdds_python/CMakeLists.txt" 2>/dev/null; then
        problems+=("Fast-DDS-python 源码目录存在但版本声明与 ${PYTHON_VER} 不符")
    fi

    # swig 4.0.2 deb（按本机架构）纳入源码包检查——系统 swig 非 4.0.2 时，
    # python 绑定阶段的 swig 安装完全依赖它（YomkDds 提供，禁联网下载）
    local host_arch
    host_arch="$(dpkg --print-architecture 2>/dev/null || echo unknown)"
    if ! compgen -G "${SRC_DIR}/swig4.0_*_${host_arch}.deb" >/dev/null 2>&1; then
        problems+=("缺少 swig 4.0.2 安装包: swig4.0_*_${host_arch}.deb（YomkDds 提供，获取链接见 docs/manual/thirdparty-rebuild.md）")
    fi

    if [ ${#problems[@]} -gt 0 ]; then
        echo "[ERROR] 源码压缩包检查失败（脚本基线: Fast-DDS ${FASTDDS_VER} 配套依赖集）:" >&2
        local p
        for p in "${problems[@]}"; do
            echo "  - ${p}" >&2
        done
        die "请将 3.6.1 所需的 7 个官方发布压缩包与 swig4.0 deb 放入 ${SRC_DIR} 后重跑"
    fi
    info "源码检查通过: 7 个压缩包 + swig4.0 deb 齐全（Fast-DDS ${FASTDDS_VER} 配套依赖集），版本声明一致"
}

# ========== 预检 2：编译环境完整性，缺失时询问是否自动安装 ==========
check_env() {
    local missing=()
    local problems=()

    # 编译器（gcc-13 等超出 apt 源的版本允许 PATH 上的软链，如 xPack 工具链）
    if ! command -v "${CC_NAME}" >/dev/null 2>&1 \
        || ! command -v "${CXX_NAME}" >/dev/null 2>&1; then
        missing+=("${CC_NAME} ${CXX_NAME}")
    fi
    for cmd in cmake git java python3; do
        if ! command -v "${cmd}" >/dev/null 2>&1; then
            missing+=("${cmd}")
        fi
    done
    # 系统库头文件（按产物检查，非 dpkg 包名）+ 最低版本校验
    # （三个库版本跟随发行版、不钉死：Fast DDS 3.6.x 上游以发行版包为兼容基准——
    #   22.04: asio 1.18.1 / tinyxml2 9.0 / openssl 3.0.2，24.04: 更高，均满足其要求
    #   tinyxml2 ≥6、openssl ≥3；asio 无官方最低版本，仅校验存在）
    [ -e /usr/include/asio.hpp ]           || missing+=(libasio-dev)
    [ -e /usr/include/tinyxml2.h ]         || missing+=(libtinyxml2-dev)
    [ -e /usr/include/openssl/ssl.h ]      || missing+=(libssl-dev)
    if [ -e /usr/include/tinyxml2.h ] \
        && ! grep -q "#define TINYXML2_MAJOR_VERSION 6\|7\|8\|9\|1[0-9]" /usr/include/tinyxml2.h 2>/dev/null \
        && ! grep -q "static const int TIXML2_MAJOR_VERSION = 6\|7\|8\|9\|1[0-9]" /usr/include/tinyxml2.h 2>/dev/null; then
        problems+=("tinyxml2 版本过低（要求 ≥6.0）：请安装 libtinyxml2-dev ≥6")
    fi
    if [ -e /usr/include/openssl/opensslv.h ] \
        && ! grep -qE "# *define +OPENSSL_VERSION_MAJOR +[3-9]" /usr/include/openssl/opensslv.h 2>/dev/null; then
        problems+=("openssl 版本过低（Fast DDS 3.6.x 要求 OpenSSL 3.x）：请安装 libssl-dev ≥3.0")
    fi
    PYINC="$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["include"])' 2>/dev/null || true)"
    if [ -z "${PYINC}" ] || [ ! -e "${PYINC}/Python.h" ]; then
        missing+=(python3-dev)
    fi
    # swig：只认 4.0.2。系统已是 → 直接用；否则从源码目录的 swig deb 安装
    # （deb 已在 check_sources 强制预检：本机架构匹配、YomkDds 提供、安装免联网）
    SWIG_BIN=""
    if command -v swig >/dev/null 2>&1 \
        && swig -version 2>/dev/null | grep -q "Version 4.0.2"; then
        SWIG_BIN="swig"
    else
        local host_arch
        host_arch="$(dpkg --print-architecture 2>/dev/null || echo unknown)"
        local swig_deb
        swig_deb="$(ls "${SRC_DIR}"/swig4.0_*_"${host_arch}".deb 2>/dev/null | head -1)"
        if [ -z "${swig_deb}" ]; then
            # 理论上 check_sources 已拦截；兜底提示（系统 swig 非 4.0.2 时无 deb 无法继续）
            die "系统 swig 非 4.0.2 且源码目录缺少 swig deb（swig4.0_*_${host_arch}.deb）——请补齐后重跑"
        fi
        info "系统 swig 非 4.0.2，从源码包安装: $(basename "${swig_deb}")"
        ${SUDO} apt install -y "${swig_deb}" \
            || die "swig deb 安装失败（多为依赖缺失且离线）——改用源码编译 swig 4.0.2，见 docs/manual/thirdparty-rebuild.md「手动安装 swig 4.0.2」"
        SWIG_BIN="$(basename "${swig_deb}" | cut -d_ -f1)"
    fi

    if [ ${#problems[@]} -gt 0 ]; then
        echo "[ERROR] 编译环境存在无法自动安装的问题:" >&2
        local p
        for p in "${problems[@]}"; do
            echo "  - ${p}" >&2
        done
        die "解决上述问题后重跑"
    fi

    if [ ${#missing[@]} -eq 0 ]; then
        info "编译环境检查通过（${CC_NAME} $(${CXX_NAME} -dumpversion 2>/dev/null)）"
        return
    fi

    warn "编译环境缺失以下依赖: ${missing[*]}"
    # 非交互（stdin 关闭/EOF）时默认不安装，交由用户手动处理
    local ans=""
    read -r -p "是否自动安装缺失的编译环境? (y/n，默认 n): " ans || ans=""
    if [ "${ans}" != "y" ] && [ "${ans}" != "Y" ]; then
        die "编译环境不完整。可手动安装后重跑（gcc-13 不在 Ubuntu 22.04 默认源，\
可用 ubuntu-toolchain-r/test PPA 或 xPack 工具链软链到 PATH）"
    fi

    # 自动安装：apt 可装项走 apt；编译器缺失优先 apt，源里没有则报错并给替代方案
    local apt_missing=()
    local m
    for m in "${missing[@]}"; do
        case "${m}" in
            ${CC_NAME}|${CXX_NAME})
                if apt-cache show "${CXX_NAME}" >/dev/null 2>&1; then
                    apt_missing+=("${CC_NAME}" "${CXX_NAME}")
                elif [ "${COMPILER_FAMILY}" = "gcc" ] && [ "${COMPILER_VER}" -ge 13 ] \
                    && command -v add-apt-repository >/dev/null 2>&1; then
                    # jammy 等源无 gcc-13+：经 ubuntu-toolchain-r/test PPA 安装
                    # （工具类联网，随本次 y 同意一并执行）
                    ${SUDO} add-apt-repository -y ppa:ubuntu-toolchain-r/test \
                        || die "ubuntu-toolchain-r/test PPA 添加失败——可改用 xPack 工具链软链到 PATH"
                    ${SUDO} apt-get update -y
                    apt_missing+=("${CC_NAME}" "${CXX_NAME}")
                else
                    die "apt 源中没有 ${CC_NAME}。Ubuntu 22.04 默认源只提供 gcc 9/10/11/12 与 clang 11-15；\
gcc 更高版本可用 ubuntu-toolchain-r/test PPA 或 xPack 工具链（软链 gcc-13/g++-13 到 PATH 即可）"
                fi
                ;;
            *) apt_missing+=("${m}") ;;
        esac
    done
    if [ ${#apt_missing[@]} -gt 0 ]; then
        ${SUDO} apt-get update -y
        ${SUDO} apt-get install -y "${apt_missing[@]}" || die "依赖自动安装失败，请按上述清单手动安装后重跑"
    fi
    command -v "${CXX_NAME}" >/dev/null 2>&1 \
        || die "编译器 ${CC_NAME} / ${CXX_NAME} 仍不可用"

    # cmake pip 补装（jammy apt 的 3.22 不满足 python 绑定的 ≥3.24）
    if [ "${CMAKE_NEED_PIP:-}" = "yes" ]; then
        pip3 install --user cmake
        hash -r
        command -v cmake >/dev/null 2>&1 \
            || die "cmake pip 安装完成但未在 PATH 生效（~/.local/bin 需在 PATH 中）"
        info "cmake 版本: $(cmake --version | awk 'NR==1{print $3}')"
    fi
    info "编译环境安装完成（${CC_NAME}）"
}

# ========== 单个 CMake 包的编译安装 ==========
# 说明：
#   - 通过环境变量 CC/CXX 透传编译器（foonathan_memory_vendor 的
#     ExternalProject 内层构建不会继承 -DCMAKE_*_COMPILER，只认 CC/CXX）
#   - 关闭 CMake 用户/系统包注册表并忽略 /opt/ros/*，防止 ROS 安装树
#     （PATH 里的 /opt/ros/*/bin）泄漏出旧版 foonathan_memory / fastcdr
build_install() {  # build_install <src_dir> <name> <prefix> [额外CMake参数...]
    local src="$1"; shift
    local name="$1"; shift
    local prefix="$1"; shift
    local build_dir="${BUILD_ROOT}/${name}"

    info "==== 编译安装 ${name}（${CC_NAME}，${JOBS} 线程）===="
    mkdir -p "${build_dir}"
    CC="${CC_NAME}" CXX="${CXX_NAME}" \
    cmake -S "${src}" -B "${build_dir}" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="${prefix}" \
        -DCMAKE_C_COMPILER="${CC_NAME}" \
        -DCMAKE_CXX_COMPILER="${CXX_NAME}" \
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF \
        -DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF \
        -DCMAKE_IGNORE_PREFIX_PATH="/opt/ros/humble" \
        "$@" > "${BUILD_ROOT}/${name}-configure.log" 2>&1 \
        || die "${name} 配置失败，日志: ${BUILD_ROOT}/${name}-configure.log"

    cmake --build "${build_dir}" -j "${JOBS}" \
        > "${BUILD_ROOT}/${name}-build.log" 2>&1 \
        || die "${name} 编译失败，日志: ${BUILD_ROOT}/${name}-build.log"

    cmake --install "${build_dir}" \
        > "${BUILD_ROOT}/${name}-install.log" 2>&1 \
        || die "${name} 安装失败，日志: ${BUILD_ROOT}/${name}-install.log"

    info "==== ${name} 完成 ===="
}

# ========== Fast-DDS-Gen（Java/Gradle，无 GCC 编译） ==========
build_gen() {
    local gen_src="${SRC_DIR}/Fast-DDS-Gen-${GEN_VER}"
    local gen_out="${OUT_ROOT}/${GEN_NAME}/Fast-DDS-Gen-${GEN_VER}"

    extract_pkg "Fast-DDS-Gen-${GEN_VER}"
    extract_pkg "IDL-Parser-${IDL_PARSER_VER}"

    # gradle 依赖子模块源码 thirdparty/idl-parser（压缩包里是空目录），
    # 用 IDL-Parser 压缩包内容填充
    if [ ! -f "${gen_src}/thirdparty/idl-parser/build.gradle" ]; then
        info "填充 gen 子模块: thirdparty/idl-parser <- IDL-Parser-${IDL_PARSER_VER}"
        rm -rf "${gen_src}/thirdparty/idl-parser"
        cp -r "${SRC_DIR}/IDL-Parser-${IDL_PARSER_VER}" "${gen_src}/thirdparty/idl-parser"
    fi

    # build.gradle 的 submodulesUpdate 任务会执行 git submodule update --init；
    # 压缩包无 .git，先本地 init 一个空仓使该任务空跑通过
    if [ ! -e "${gen_src}/.git" ]; then
        git -C "${gen_src}" init -q
        git -C "${gen_src}" add -A
        git -C "${gen_src}" -c user.name=build_fastdds -c user.email=build@localhost \
            commit -qm "in-place source snapshot for offline build"
    fi

    if [ ! -f "${gen_src}/share/fastddsgen/java/fastddsgen.jar" ]; then
        info "==== 构建 Fast-DDS-Gen（gradle，需 Java 17）===="
        # 显式钉 GRADLE_USER_HOME：JVM 在映射 uid 环境（如 unshare -r）下把 user.home
        # 解析为 passwd 中 root 的家目录而非 $HOME，wrapper 会试图写不可写的 /root/.gradle
        export GRADLE_USER_HOME="${GRADLE_USER_HOME:-${HOME}/.gradle}"
        # gradle 发行版缓存检查：check_env 阶段已征得下载同意（YOMK_GRADLE_CONSENT=y）；
        # 未同意且未缓存 → 终止（源码包禁联网，工具类联网需用户确认）
        local dist_url="$(sed -n 's/^distributionUrl=//p' "${gen_src}/gradle/wrapper/gradle-wrapper.properties" 2>/dev/null | tr -d '\\')"
        local dist_base="$(basename "${dist_url:-gradle-bin}" .zip)"
        if ! compgen -G "${GRADLE_USER_HOME}/wrapper/dists/${dist_base}/*" >/dev/null 2>&1; then
            if [ "${YOMK_GRADLE_CONSENT:-}" != "y" ]; then
                die "gradle 发行版（${dist_base}）未缓存且未获下载同意。\
可从在线机拷贝 \${HOME}/.gradle/wrapper/dists/${dist_base} 目录，或重跑并在编译环境确认环节同意下载"
            fi
            warn "gradle 发行版（${dist_base}）未缓存，按编译环境确认结果联网下载"
        fi
        (cd "${gen_src}" && ./gradlew --no-daemon assemble > "${BUILD_ROOT}/fastdds-gen-build.log" 2>&1) \
            || die "Fast-DDS-Gen 编译失败，日志: ${BUILD_ROOT}/fastdds-gen-build.log"
    fi

    # 组装成 thirdparty 参考布局：scripts/ + share/fastddsgen/java/fastddsgen.jar
    #   - scripts/ 下三件为压缩包自带（fastddsgen 为相对路径包装脚本，与参考一致）
    #   - scripts/gen/.gitkeep 与 scripts/rpc.idl 为参考树中的使用说明配套件（见 thirdparty/docs/fastdds_readme.md）
    mkdir -p "${gen_out}/share/fastddsgen/java" "${gen_out}/scripts/gen"
    cp -r "${gen_src}/scripts/fastddsgen"        "${gen_out}/scripts/"
    cp -r "${gen_src}/scripts/fastddsgen.bat"    "${gen_out}/scripts/"
    cp -r "${gen_src}/scripts/fastddsgen.in"     "${gen_out}/scripts/"
    touch "${gen_out}/scripts/gen/.gitkeep"
    if [ ! -f "${gen_out}/scripts/rpc.idl" ]; then
        printf 'struct RPCString\n{\n    string s;\n};' > "${gen_out}/scripts/rpc.idl"
    fi
    cp "${gen_src}/share/fastddsgen/java/fastddsgen.jar" "${gen_out}/share/fastddsgen/java/"

    info "==== Fast-DDS-Gen 完成: ${gen_out} ===="
}

# ========== 主流程 ==========
# 预检不过不编译：先源码（齐全性+版本一致性），后编译环境（缺失可询问自动安装）
check_sources
check_env

mkdir -p "${BUILD_ROOT}" "${OUT_ROOT}"

# 透传给 foonathan_memory_vendor 的 ExternalProject 内层构建（build 阶段生效）
export CC="${CC_NAME}"
export CXX="${CXX_NAME}"

# ---- 离线关键：vendor 包 ExternalProject 会 git clone github 的 memory 源 ----
# memory-<ver>.tar.gz 解压成本地仓库后，用 GIT_CONFIG_GLOBAL 把
# https://github.com/eProsima/memory.git 重定向到 file:// 本地路径，全程零联网
extract_pkg "memory-${MEMORY_VER}" --archive "memory-vendor-${MEMORY_VER}" --rename "memory-vendor-${MEMORY_VER}"
if [ ! -d "${SRC_DIR}/memory-${MEMORY_VER}/.git" ]; then
    git -C "${SRC_DIR}/memory-${MEMORY_VER}" init -q
    git -C "${SRC_DIR}/memory-${MEMORY_VER}" add -A
    git -C "${SRC_DIR}/memory-${MEMORY_VER}" -c user.name=build_fastdds -c user.email=build@localhost \
        commit -qm "in-place source snapshot for offline clone"
fi
# ExternalProject 会 checkout GIT_TAG（vendor-<ver>）——无条件补打 tag（幂等），
# 兜底历史遗留的半快照目录（有 commit 无 tag 会报 invalid reference）
git -C "${SRC_DIR}/memory-${MEMORY_VER}" tag -f "vendor-${MEMORY_VER}" >/dev/null
# 重定向配置随代存放于 BUILD_ROOT（vendor 构建期间必需；非缓存，每次运行重写）
mkdir -p "${BUILD_ROOT}/git_redirect"
cat > "${BUILD_ROOT}/git_redirect/gitconfig" <<EOF
[url "file://${SRC_DIR}/memory-${MEMORY_VER}"]
	insteadOf = https://github.com/eProsima/memory.git
EOF
export GIT_CONFIG_GLOBAL="${BUILD_ROOT}/git_redirect/gitconfig"

info "基线版本: Fast-DDS ${FASTDDS_VER} / fastcdr ${FASTCDR_VER} / foonathan_memory_vendor ${FOONATHAN_VER} / python ${PYTHON_VER} / gen ${GEN_VER}"

# ---- C++ 库三件（安装进同一个 install 树，与 thirdparty/<族>-<N>/Fast-DDS-<ver>/install 一致） ----
# vendor 包需强制 vendored 构建：若系统（如 /opt/ros）已装 foonathan_memory，
# vendor 会探测到并跳过内层构建，导致安装树缺 include/foonathan 等产物
extract_pkg "foonathan_memory_vendor-${FOONATHAN_VER}"
build_install "${SRC_DIR}/foonathan_memory_vendor-${FOONATHAN_VER}" "foonathan_memory_vendor" \
    "${DDS_INSTALL}" "${POLICY_MIN}" -DFOONATHAN_MEMORY_FORCE_VENDORED_BUILD=ON -DBUILD_SHARED_LIBS=ON

extract_pkg "Fast-CDR-${FASTCDR_VER}"
build_install "${SRC_DIR}/Fast-CDR-${FASTCDR_VER}" "fastcdr" \
    "${DDS_INSTALL}" "${POLICY_MIN}"

extract_pkg "Fast-DDS-${FASTDDS_VER}"
build_install "${SRC_DIR}/Fast-DDS-${FASTDDS_VER}" "fastdds" \
    "${DDS_INSTALL}" "${POLICY_MIN}" -DSECURITY=ON

# ---- Python 绑定（依赖上面装好的 fastcdr/foonathan/fastdds）----
# CMakeLists 位于源码树的 fastdds_python/ 子目录
extract_pkg "Fast-DDS-python-${PYTHON_VER}"
SWIG_ARGS=""
if [ -n "${SWIG_BIN}" ] && [ "${SWIG_BIN}" != "swig" ]; then
    SWIG_ARGS="-DSWIG_EXECUTABLE=$(command -v "${SWIG_BIN}")"
fi
build_install "${SRC_DIR}/Fast-DDS-python-${PYTHON_VER}/fastdds_python" "fastdds-python" \
    "${PY_INSTALL}" -DCMAKE_PREFIX_PATH="${DDS_INSTALL}" ${SWIG_ARGS}

# ---- Gen（Java，不走 CMake） ----
build_gen

# ========== 产物校验 ==========

info "输出根目录布局："
find "${OUT_ROOT}" -maxdepth 3 -mindepth 1 | sort

if [ -f "${DDS_INSTALL}/lib/libfastdds.so" ] \
    && [ -d "${DDS_INSTALL}/include/fastdds" ] \
    && [ -d "${DDS_INSTALL}/share/fastdds/cmake" ]; then
    info "校验通过：Fast-DDS 安装树齐全（${CC_NAME} 代：${OUT_ROOT}/${GEN_NAME}/）"
    if [ "${COMPILER_FAMILY}" = "gcc" ]; then
        # GCC 构建的 .so 经 GCC crt 对象嵌入编译器指纹；clang 构建的产物无此指纹
        info "编译器指纹：$(strings "${DDS_INSTALL}/lib/libfastdds.so.3.6" | grep -m1 '^GCC:')"
    fi
else
    die "校验失败：Fast-DDS 安装树缺少关键产物，请检查 ${BUILD_ROOT}/*.log"
fi

if [ -f "${PY_INSTALL}/lib/python3.10/site-packages/fastdds/__init__.py" ]; then
    info "校验通过：Fast-DDS-python 绑定已生成"
else
    warn "Fast-DDS-python 产物不完整（python 版本可能非 3.10），请检查 ${BUILD_ROOT}/fastdds-python-*.log"
fi

if [ -f "${OUT_ROOT}/${GEN_NAME}/Fast-DDS-Gen-${GEN_VER}/share/fastddsgen/java/fastddsgen.jar" ]; then
    info "校验通过：fastddsgen.jar 已生成（${CC_NAME} 代内）"
fi

info "完成。将 ${CC_NAME} 代的产物覆盖 thirdparty 即可切换基线（整代自包含，可直接打包）："
info "    cp -r ${OUT_ROOT}/${GEN_NAME}/Fast-DDS-${FASTDDS_VER} ${REPO_ROOT}/thirdparty/"
info "    cp -r ${OUT_ROOT}/${GEN_NAME}/Fast-DDS-python-${PYTHON_VER} ${REPO_ROOT}/thirdparty/"
info "    cp -r ${OUT_ROOT}/${GEN_NAME}/Fast-DDS-Gen-${GEN_VER} ${REPO_ROOT}/thirdparty/"
info "冒烟验证样例: thirdparty/test/（C++ hello_world 与 Python 绑定模块，构建方法见 thirdparty/test/README.md）"
