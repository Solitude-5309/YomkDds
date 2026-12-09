#!/usr/bin/env bash
#
# scripts/build_fastdds_3.6.1.sh —— 从源码压缩包重建 thirdparty 三件套
#
# 功能：
#   以 $SRC_DIR（-d）中的 eProsima 官方发布压缩包（*.tar.gz，与压缩包同名的
#   目录已解压则跳过）为源，按 -o 指定的 thirdparty 风格根目录重建：
#
#       <o>/Fast-DDS-<ver>/install/          foonathan_memory_vendor + fastcdr + fastdds
#       <o>/Fast-DDS-python-<ver>/install/   SWIG Python 绑定（需 swig 4.0.x + python3-dev）
#       <o>/Fast-DDS-Gen-<ver>/              fastddsgen.jar + scripts（需 Java 17）
#
#   产物布局与仓库 thirdparty/ 完全一致，可直接覆盖/替换 thirdparty 使用。
#   版本号从压缩包文件名自动探测（同族多个版本时取最高），换版本只需放入
#   对应压缩包，无需改脚本。
#
# 用法：
#   ./scripts/build_fastdds_3.6.1.sh [--gcc N] [-d DIR] [-o DIR] [-j N]
#
# 参数：
#   --gcc N        GCC 大版本号（同时用于 C 编译器 gcc-N 与 C++ 编译器 g++-N），
#                  缺失时自动尝试 apt 安装（Ubuntu 22.04 默认源无 gcc-13）
#   -d DIR         源码目录（内含官方发布压缩包；默认 <仓库根>/tmp/source_code，
#                  相对路径按仓库根解析）
#   -o DIR         thirdparty 风格输出根目录（默认 <仓库根>/tmp/thirdparty）
#   -j N           并行编译线程数（默认 nproc）
#   -h | --help    显示本帮助

set -e
set -o pipefail

# ========== 仓库定位 ==========
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# ========== 默认参数 ==========
GCC_VER="11"
SRC_DIR="${REPO_ROOT}/tmp/source_code"
OUT_ROOT="${REPO_ROOT}/tmp/thirdparty"
JOBS="$(nproc)"

usage() { sed -n '2,26p' "${BASH_SOURCE[0]}"; exit 0; }

# ========== 参数解析 ==========
while [ $# -gt 0 ]; do
    case "$1" in
        --gcc)      GCC_VER="$2"; shift 2 ;;
        -d)         SRC_DIR="$2"; shift 2 ;;
        -o)         OUT_ROOT="$2"; shift 2 ;;
        -j)         JOBS="$2"; shift 2 ;;
        -h|--help)  usage ;;
        *) echo "未知参数: $1"; usage ;;
    esac
done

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

# ========== 压缩包探测与解压 ==========
# 压缩包与解压目录同名对应：<dir>.tar.gz 解压出 <dir>/
# glob 用 [0-9]* 锚定版本段开头，避免 Fast-DDS-* 误匹配 Fast-DDS-python-* / Fast-DDS-Gen-*
detect_version() {  # detect_version <前缀> 例: detect_version "Fast-DDS-" -> 3.6.1
    local latest
    latest="$(ls -1 "${SRC_DIR}/${1}"[0-9]*.tar.gz 2>/dev/null | sed "s|.*/${1}||; s|\.tar\.gz$||" | sort -V | tail -1)"
    [ -n "${latest}" ] || die "未在 ${SRC_DIR} 找到 ${1}<版本号>.tar.gz 压缩包"
    echo "${latest}"
}

extract_pkg() {  # extract_pkg <名称>（= 压缩包名去掉 .tar.gz）
    local name="$1"
    local archive="${SRC_DIR}/${name}.tar.gz"
    [ -e "${archive}" ] || die "缺少压缩包: ${archive}"
    if [ -d "${SRC_DIR}/${name}" ]; then
        info "源码已存在，跳过解压: ${name}"
    else
        info "解压 ${name}.tar.gz ..."
        tar xzf "${archive}" -C "${SRC_DIR}"
        [ -d "${SRC_DIR}/${name}" ] || die "解压后未得到目录 ${SRC_DIR}/${name}（压缩包顶层名与包名不一致）"
    fi
}

# CMake 4.x 移除了对 <3.5 的策略兼容，老工程需放行
POLICY_MIN="-DCMAKE_POLICY_VERSION_MINIMUM=3.5"

# 版本自动探测
FOONATHAN_VER="$(detect_version "foonathan_memory_vendor-")"
FASTCDR_VER="$(detect_version "Fast-CDR-")"
FASTDDS_VER="$(detect_version "Fast-DDS-")"
PYTHON_VER="$(detect_version "Fast-DDS-python-")"
GEN_VER="$(detect_version "Fast-DDS-Gen-")"
IDL_PARSER_VER="$(detect_version "IDL-Parser-")"

# 关键安装路径
DDS_INSTALL="${OUT_ROOT}/Fast-DDS-${FASTDDS_VER}/install"
PY_INSTALL="${OUT_ROOT}/Fast-DDS-python-${PYTHON_VER}/install"

# ========== 编译器检查 ==========
check_compiler() {
    if command -v "gcc-${GCC_VER}" >/dev/null 2>&1 \
        && command -v "g++-${GCC_VER}" >/dev/null 2>&1; then
        info "使用编译器 gcc-${GCC_VER} / g++-${GCC_VER} ($(g++-${GCC_VER} -dumpversion))"
        return
    fi
    warn "未找到 gcc-${GCC_VER} / g++-${GCC_VER}，尝试 apt 安装..."
    if ! apt-cache show "g++-${GCC_VER}" >/dev/null 2>&1; then
        die "apt 源中没有 g++-${GCC_VER}。Ubuntu 22.04 默认源只提供 gcc 9/10/11/12；\
更高版本需添加 ubuntu-toolchain-r/test PPA 或使用 Ubuntu 24.04。"
    fi
    ${SUDO} apt-get update -y
    ${SUDO} apt-get install -y "gcc-${GCC_VER}" "g++-${GCC_VER}"
    command -v "g++-${GCC_VER}" >/dev/null 2>&1 \
        || die "gcc-${GCC_VER} / g++-${GCC_VER} 安装失败"
    info "编译器安装完成: g++-${GCC_VER} ($(g++-${GCC_VER} -dumpversion))"
}

# ========== 系统依赖检查（按产物检查，而非 dpkg 包名） ==========
check_and_install_deps() {
    local MISSING=()

    if [ ! -e /usr/include/asio.hpp ]; then
        MISSING+=(libasio-dev)
    fi
    if [ ! -e /usr/include/tinyxml2.h ]; then
        MISSING+=(libtinyxml2-dev)
    fi
    if [ ! -e /usr/include/openssl/ssl.h ]; then
        MISSING+=(libssl-dev)
    fi
    for cmd in git cmake java; do
        if ! command -v "${cmd}" >/dev/null 2>&1; then
            MISSING+=("${cmd}")
        fi
    done
    # swig 需 <4.2（Fast DDS Python 绑定要求），Ubuntu 22.04 的 swig 为 4.0.x
    if ! command -v swig >/dev/null 2>&1; then
        MISSING+=(swig)
    fi
    PYINC="$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["include"])' 2>/dev/null || true)"
    if [ -z "${PYINC}" ] || [ ! -e "${PYINC}/Python.h" ]; then
        MISSING+=(python3-dev)
    fi

    if [ ${#MISSING[@]} -eq 0 ]; then
        info "系统依赖已安装，跳过"
        return
    fi
    warn "检测到以下依赖未安装：${MISSING[*]}"
    ${SUDO} apt-get update -y
    ${SUDO} apt-get install -y "${MISSING[@]}"
    info "系统依赖安装完成"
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
    local build_dir="${SRC_DIR}/build/${name}"

    info "==== 编译安装 ${name}（gcc-${GCC_VER}，${JOBS} 线程）===="
    mkdir -p "${build_dir}"
    CC="gcc-${GCC_VER}" CXX="g++-${GCC_VER}" \
    cmake -S "${src}" -B "${build_dir}" \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="${prefix}" \
        -DCMAKE_C_COMPILER="gcc-${GCC_VER}" \
        -DCMAKE_CXX_COMPILER="g++-${GCC_VER}" \
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF \
        -DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF \
        -DCMAKE_IGNORE_PREFIX_PATH="/opt/ros/humble" \
        "$@" > "${SRC_DIR}/build/${name}-configure.log" 2>&1 \
        || die "${name} 配置失败，日志: ${SRC_DIR}/build/${name}-configure.log"

    cmake --build "${build_dir}" -j "${JOBS}" \
        > "${SRC_DIR}/build/${name}-build.log" 2>&1 \
        || die "${name} 编译失败，日志: ${SRC_DIR}/build/${name}-build.log"

    cmake --install "${build_dir}" \
        > "${SRC_DIR}/build/${name}-install.log" 2>&1 \
        || die "${name} 安装失败，日志: ${SRC_DIR}/build/${name}-install.log"

    info "==== ${name} 完成 ===="
}

# ========== Fast-DDS-Gen（Java/Gradle，无 GCC 编译） ==========
build_gen() {
    local gen_src="${SRC_DIR}/Fast-DDS-Gen-${GEN_VER}"
    local gen_out="${OUT_ROOT}/Fast-DDS-Gen-${GEN_VER}"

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
        (cd "${gen_src}" && ./gradlew --no-daemon assemble > "${SRC_DIR}/build/fastdds-gen-build.log" 2>&1) \
            || die "Fast-DDS-Gen 编译失败，日志: ${SRC_DIR}/build/fastdds-gen-build.log"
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
mkdir -p "${SRC_DIR}/build" "${OUT_ROOT}"

check_compiler
check_and_install_deps

# 透传给 foonathan_memory_vendor 的 ExternalProject 内层构建（build 阶段生效）
export CC="gcc-${GCC_VER}"
export CXX="g++-${GCC_VER}"

info "探测到版本: Fast-DDS ${FASTDDS_VER} / fastcdr ${FASTCDR_VER} / foonathan_memory_vendor ${FOONATHAN_VER} / python ${PYTHON_VER} / gen ${GEN_VER}"

# ---- C++ 库三件（安装进同一个 install 树，与 thirdparty/Fast-DDS-<ver>/install 一致） ----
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
build_install "${SRC_DIR}/Fast-DDS-python-${PYTHON_VER}/fastdds_python" "fastdds-python" \
    "${PY_INSTALL}" -DCMAKE_PREFIX_PATH="${DDS_INSTALL}"

# ---- Gen（Java，不走 CMake） ----
build_gen

# ========== 产物校验 ==========

info "输出根目录布局："
find "${OUT_ROOT}" -maxdepth 2 -mindepth 1 | sort

if [ -f "${DDS_INSTALL}/lib/libfastdds.so" ] \
    && [ -d "${DDS_INSTALL}/include/fastdds" ] \
    && [ -d "${DDS_INSTALL}/share/fastdds/cmake" ]; then
    info "校验通过：Fast-DDS 安装树齐全"
    info "GCC 版本确认：$(strings "${DDS_INSTALL}/lib/libfastdds.so.3.6" | grep -m1 '^GCC:')"
else
    die "校验失败：Fast-DDS 安装树缺少关键产物，请检查 tmp/source_code/build/*.log"
fi

if [ -f "${PY_INSTALL}/lib/python3.10/site-packages/fastdds/__init__.py" ]; then
    info "校验通过：Fast-DDS-python 绑定已生成"
else
    warn "Fast-DDS-python 产物不完整（python 版本可能非 3.10），请检查 build/fastdds-python-*.log"
fi

if [ -f "${OUT_ROOT}/Fast-DDS-Gen-${GEN_VER}/share/fastddsgen/java/fastddsgen.jar" ]; then
    info "校验通过：fastddsgen.jar 已生成"
fi

info "完成。可整体替换 thirdparty 对应目录使用。"
info "冒烟验证样例: thirdparty/test/（C++ hello_world 与 Python 绑定模块，构建方法见 thirdparty/test/README.md）"
