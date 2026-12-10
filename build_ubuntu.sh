#!/bin/bash
# 一键编译脚本（交互式）
# 用法:
#   source build_ubuntu.sh                     # 默认模式：系统编译器 + 仓库 thirdparty，安装到指定前缀（历史行为不变）
#   source build_ubuntu.sh --gcc 9             # 多编译器模式：GCC 9 编译，产物全部落 build-<族>-<N>/ 分代构建目录，不触碰 /opt/yomk
#   source build_ubuntu.sh --clang 15          # 多编译器模式：Clang 15 编译，同上
#   支持范围: --gcc 9/10/11/12/13, --clang 11/12/13/14/15
#
# 多编译器模式说明:
#   - 第三方安装树指向 thirdparty/<族>-<N>/Fast-DDS-3.6.1/install（先跑
#     scripts/build_fastdds_3.6.1.sh --gcc|--clang <N> -o <仓库>/thirdparty 生成对应代；
#     仓库自带 gcc-11 代作为预编译基线，其他版本由用户按文档重编）
#   - 编译目录分代命名: build-<族>-<N>、build_idl-<族>-<N>（IDL 未变时增量秒级，
#     各代互不覆盖）
#   - 安装目录: build-<族>-<N>/install（内含本代 libYomkDds/libstd_msgs + 代内
#     Fast-DDS 安装树与 fastddsgen），不写 /opt/yomk、不注册 ldconfig，
#     示例/测试运行用 LD_LIBRARY_PATH 前置该 install/lib 目录
#   - gcc-13（xPack）自动注入: exe 链接 rpath-link + 运行环境 LD_LIBRARY_PATH
#     前置 xpack lib64（GLIBCXX_3.4.32）
#
# 脚本主流程封装在 main() 内：失败经函数内 return 立即中止后续步骤，
# 尾部按 source/直接执行分别用 return/exit 传递退出码——
# 直接执行时若沿用顶层 return，bash 不会退出脚本，失败仍会跑完全流程并误报“编译完成”
# 默认模式依次交互询问 YomkServer 安装路径（前置路径）与扩展安装路径，默认均取环境变量 YOMK_PREFIX_PATH，可修改
# 多编译器模式免交互：YomkServer 取 YOMK_PREFIX_PATH，安装路径固定 build-<族>-<N>/install
# 随后询问是否编译 test 测试树（仅供开发验证，不安装）：直接回车=跳过，输入 y=编译（多编译器模式默认 y）
# 扩展库与 YomkServer 安装到一起（头文件由 YomkServer::YomkServer 的 INTERFACE include 统一提供）
# 安装后将扩展 lib 注册到系统动态库搜索路径（复用 yomk.conf）并刷新 ldconfig 缓存，新开任意终端即可找到扩展 so
# （多编译器模式不注册不刷新：产物自包含于构建目录 install/，运行用 LD_LIBRARY_PATH）

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_NAME="YomkDds"

# ========== 多编译器参数解析（默认模式不受影响） ==========
COMPILER_FAMILY=""
COMPILER_VER=""
while [ $# -gt 0 ]; do
    case "$1" in
        --gcc)    COMPILER_FAMILY="gcc";   COMPILER_VER="$2"; shift 2 ;;
        --clang)  COMPILER_FAMILY="clang"; COMPILER_VER="$2"; shift 2 ;;
        *) echo "未知参数: $1（支持 --gcc N / --clang N）"; exit 2 ;;
    esac
done

MULTI_MODE=""
if [ -n "${COMPILER_FAMILY}" ]; then
    MULTI_MODE="1"
    GEN_NAME="${COMPILER_FAMILY}-${COMPILER_VER}"
    CC_NAME="${COMPILER_FAMILY}-${COMPILER_VER}"
    case "${COMPILER_FAMILY}" in
        gcc)   CXX_NAME="g++-${COMPILER_VER}" ;;
        clang) CXX_NAME="clang++-${COMPILER_VER}" ;;
    esac
    # 编译器必须已就位（预检不通过立即中止；不自动安装——编译器由环境/工具链提供）
    if ! command -v "${CC_NAME}" >/dev/null 2>&1 || ! command -v "${CXX_NAME}" >/dev/null 2>&1; then
        echo "错误: 编译器 ${CC_NAME} / ${CXX_NAME} 不可用"
        [ "${COMPILER_FAMILY}" = "gcc" ] && [ "${COMPILER_VER}" = "13" ] && \
            echo "提示: gcc-13 可用 xPack 工具链软链到 PATH（本机: ~/workspace/git_store/YomkServer/tmp/xpack-gcc-13.2.0-1）"
        exit 2
    fi
    # 第三方代目录必须已就位（thirdparty/<族>-<N>/，仓库自带 gcc-11 代基线，
    # 由 scripts/build_fastdds_3.6.1.sh --<族> <N> -o <仓库>/thirdparty 产出）
    GEN_DDS_INSTALL="${SCRIPT_DIR}/thirdparty/${GEN_NAME}/Fast-DDS-3.6.1/install"
    if [ ! -f "${GEN_DDS_INSTALL}/lib/libfastdds.so" ]; then
        echo "错误: 第三方代目录缺失: ${GEN_DDS_INSTALL}"
        echo "      先运行: ./scripts/build_fastdds_3.6.1.sh --${COMPILER_FAMILY} ${COMPILER_VER} -o ${SCRIPT_DIR}/thirdparty"
        exit 2
    fi
fi

BUILD_DIR="${SCRIPT_DIR}/build${MULTI_MODE:+-${GEN_NAME}}"
EXAMPLES_DIR="${SCRIPT_DIR}/examples"
EXAMPLES_BUILD_DIR="${BUILD_DIR}/examples"
TEST_DIR="${SCRIPT_DIR}/test"
TEST_BUILD_DIR="${BUILD_DIR}/test"
IDL_BUILD_DIR="${SCRIPT_DIR}/build_idl${MULTI_MODE:+-${GEN_NAME}}"
_ORIG_DIR="$(pwd)"

# 路径规范化：展开 ~ 、相对路径补全
_normalize_path() {
    local p="$1"
    p="${p/#\~/$HOME}"
    if [[ -n "${p}" && "${p}" != /* ]]; then
        p="$(pwd)/${p}"
    fi
    echo "${p}"
}

if [ -z "${YOMK_PREFIX_PATH}" ]; then
    echo "警告: 未检测到环境变量 YOMK_PREFIX_PATH，可能未通过 build_ubuntu.sh 安装 YomkServer，请手动输入安装路径"
fi

# 交互询问 YomkServer 安装路径（前置路径），默认取环境变量 YOMK_PREFIX_PATH。
# 主流程封装在 main() 内：函数内 return 在 source 与 bash 直接执行两种模式下都能
# 立即中止后续步骤（直接执行时顶层 return 不会退出脚本，是失败仍报“编译完成”的根因）。
main() {
# YomkServer 安装路径：多编译器模式免交互直接取 YOMK_PREFIX_PATH；默认模式交互询问
if [ -n "${MULTI_MODE}" ]; then
    YOMK_SERVER_PATH="${YOMK_PREFIX_PATH:-/opt/yomk}"
else
    read -r -p "请输入 YomkServer 安装路径 [默认: ${YOMK_PREFIX_PATH:-无}]: " _INPUT_PREFIX
    YOMK_SERVER_PATH="$(_normalize_path "${_INPUT_PREFIX:-${YOMK_PREFIX_PATH}}")"
fi
if [ -z "${YOMK_SERVER_PATH}" ]; then
    echo "错误: 未指定 YomkServer 安装路径"
    return 1
fi
echo "-- YomkServer 安装路径: ${YOMK_SERVER_PATH}"

# 扩展安装路径：多编译器模式固定 build-<族>-<N>/install（自包含于构建目录，不触碰
# /opt/yomk、不依赖 tmp）；默认模式交互询问
if [ -n "${MULTI_MODE}" ]; then
    INSTALL_DIR="${BUILD_DIR}/install"
else
    read -r -p "请输入扩展安装路径 [默认: ${YOMK_PREFIX_PATH:-无}]: " _INPUT_INSTALL
    INSTALL_DIR="$(_normalize_path "${_INPUT_INSTALL:-${YOMK_PREFIX_PATH}}")"
    unset _INPUT_PREFIX _INPUT_INSTALL
fi
if [ -z "${INSTALL_DIR}" ]; then
    echo "错误: 未指定扩展安装路径"
    return 1
fi
echo "-- 扩展安装路径: ${INSTALL_DIR}"

# 是否编译 test 测试树：多编译器模式默认 y（适配验证主目标），默认模式维持交互
if [ -n "${MULTI_MODE}" ]; then
    BUILD_TEST="1"
    echo "-- 多编译器模式: test 测试树默认编译"
else
    read -r -p "是否编译 test 测试？(直接回车=否，输入 y=是): " _INPUT_TEST
    BUILD_TEST=""
    if [[ "${_INPUT_TEST}" =~ ^[Yy]$ ]]; then
        BUILD_TEST="1"
    fi
    unset _INPUT_TEST
fi

# 安装目录不可写时（如 /opt/yomk）使用 sudo 执行安装
# 目录不存在时向上找最近的已存在父目录判断；已存在目录用真实写入探测（避免新建目录属 root 导致 -w 误判）
SUDO=""
_PROBE_DIR="${INSTALL_DIR}"
while [ -n "${_PROBE_DIR}" ] && [ ! -e "${_PROBE_DIR}" ]; do
    _PROBE_DIR="$(dirname "${_PROBE_DIR}")"
done
if [ -e "${_PROBE_DIR}" ] && [ ! -w "${_PROBE_DIR}" ]; then
    SUDO="sudo"
elif [ -e "${INSTALL_DIR}" ] && ! touch "${INSTALL_DIR}/.yomk_write_test" 2>/dev/null; then
    SUDO="sudo"
else
    rm -f "${INSTALL_DIR}/.yomk_write_test" 2>/dev/null
fi
unset _PROBE_DIR

# ========== 环境检查 ==========
info() {
    echo "[INFO] $*"
}

warn() {
    echo "[WARN] $*"
}

check_and_install_deps() {
    local DEPS=(
        gcc
        swig
        python3-dev
        build-essential
        cmake
    )

    local MISSING=()

    for pkg in "${DEPS[@]}"; do
        if ! dpkg -l | grep -q "^ii  $pkg "; then
            MISSING+=("$pkg")
        fi
    done

    if [ ${#MISSING[@]} -eq 0 ]; then
        info "所有依赖已安装，跳过"
        return
    fi

    warn "检测到以下依赖未安装：${MISSING[*]}"

    read -p "是否现在安装这些依赖？(y/n，默认 y): " ANSWER
    ANSWER=${ANSWER:-y}

    if [[ "$ANSWER" =~ ^[Yy]$ ]]; then
        info "开始安装依赖..."
        sudo apt update
        sudo apt install -y "${MISSING[@]}"
        info "依赖安装完成"
    else
        warn "依赖不完整，脚本终止"
        return 1
    fi
}

# 执行环境检查
check_and_install_deps
if [ $? -ne 0 ]; then
    cd "${_ORIG_DIR}"
    return 1
fi

# 多编译器模式的 cmake 追加参数：显式编译器（AbiInfo 尊重显式指定）+ 第三方代目录重定向
# gcc-13（xPack）注入: exe 链接 rpath-link（xPack ld 无 multiarch 默认搜索路径）
#                     + 运行环境 LD_LIBRARY_PATH 前置 xpack lib64（GLIBCXX_3.4.32，
#                       系统库 stdc++ 为 GCC 12，缺 13 的符号版本）
MULTI_CMAKE_ARGS=""
XPACK_LIB64=""
if [ -n "${MULTI_MODE}" ]; then
    MULTI_CMAKE_ARGS="-DCMAKE_C_COMPILER=${CC_NAME} -DCMAKE_CXX_COMPILER=${CXX_NAME} -DYOMK_THIRD_PARTY_DIR=${GEN_DDS_INSTALL}"
    if [ "${COMPILER_FAMILY}" = "gcc" ] && [ "${COMPILER_VER}" = "13" ]; then
        MULTI_CMAKE_ARGS="${MULTI_CMAKE_ARGS} -DCMAKE_EXE_LINKER_FLAGS=-Wl,-rpath-link=/lib/x86_64-linux-gnu:/usr/lib/x86_64-linux-gnu"
        _XP_BIN_DIR="$(dirname "$(readlink -f "$(command -v "${CXX_NAME}")")")"
        if [ -d "${_XP_BIN_DIR}/../lib64" ]; then
            XPACK_LIB64="${_XP_BIN_DIR}/../lib64"
        fi
    fi
fi

# 步骤 1/3: 编译安装主库
echo ""
echo "步骤 1/3: 编译 ${PROJECT_NAME} 主库$( [ -n "${MULTI_MODE}" ] && echo "（${CC_NAME}）" )"
mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}" || return 1

cmake "${SCRIPT_DIR}" -DCMAKE_INSTALL_PREFIX="${INSTALL_DIR}" -DCMAKE_PREFIX_PATH="${YOMK_SERVER_PATH}" ${MULTI_CMAKE_ARGS}
if [ $? -ne 0 ]; then
    echo "cmake 配置失败"
    cd "${_ORIG_DIR}"
    return 1
fi

${SUDO} cmake --build . --config Release --target install
if [ $? -ne 0 ]; then
    echo "编译失败"
    cd "${_ORIG_DIR}"
    return 1
fi

cd "${_ORIG_DIR}"

# 步骤 2/3: 编译安装标准 msg 类型库（fastddsgen 生成工程，含 SWIG Python 绑定）
# 源码 msg/ 目录已删除，改用 scripts/yomkdds_build_idl.sh 一键 生成/编译/安装 idl/std_msgs.idl：
# -p 非交互传入扩展安装路径（与主库安装到一起）；-d 固定生成目录 <仓根>/build_idl（
# 已跟踪在 .gitignore build*/ 内），重复构建时 cmake 增量编译——IDL 未变时秒级完成，
# 不再每次时间戳目录全量重建；yomkdds_build_idl.sh 内部自带依赖检查、
# sudo 特权处理、目的地校正、ldconfig 刷新与导入验证，失败码透传即中止
echo ""
echo "步骤 2/3: 编译 msg 类型库（scripts/yomkdds_build_idl.sh → idl/std_msgs.idl）$( [ -n "${MULTI_MODE}" ] && echo "（${CC_NAME}）" )"
# 多编译器模式：先把第三方代的 Fast-DDS 安装树与 fastddsgen 拷入 INSTALL_DIR
# （yomkdds_build_idl.sh 以 -p 前缀解析 fastddsgen 与 fastcdr/fastdds 头及链接库，
#  std_msgs 必须与主库同编译器同依赖代）
if [ -n "${MULTI_MODE}" ]; then
    echo "-- 装配第三方代产物到 ${INSTALL_DIR} ..."
    cp -r "${GEN_DDS_INSTALL}/." "${INSTALL_DIR}/"
    GEN_ROOT="$(dirname "${GEN_DDS_INSTALL}")"
    cp -r "${GEN_ROOT}/Fast-DDS-Gen-4.3.0/scripts" "${GEN_ROOT}/Fast-DDS-Gen-4.3.0/share" "${INSTALL_DIR}/"
fi
# gcc-13（xPack）运行环境：导入自检的 python 进程加载 gcc-13 编译的 _std_msgs.so
# 需要 xpack libstdc++（GLIBCXX_3.4.32）
LD_LIBRARY_PATH="${INSTALL_DIR}/lib${XPACK_LIB64:+:${XPACK_LIB64}}" \
CC="${CC_NAME}" CXX="${CXX_NAME}" \
bash "${SCRIPT_DIR}/scripts/yomkdds_build_idl.sh" "${SCRIPT_DIR}/idl/std_msgs.idl" -p "${INSTALL_DIR}" -d "${IDL_BUILD_DIR}"
if [ $? -ne 0 ]; then
    echo "msg 类型库编译安装失败"
    cd "${_ORIG_DIR}"
    return 1
fi

# 注册扩展库路径到系统动态库搜索路径（扩展属于 yomk，复用 yomk.conf，幂等追加）
# 多编译器模式跳过：产物自包含于构建目录 install/，不污染系统缓存，
# 示例/测试运行用 LD_LIBRARY_PATH 前置本代 lib 目录
YOMK_LDCONF_FILE="/etc/ld.so.conf.d/yomk.conf"
if [ -z "${MULTI_MODE}" ]; then
if ! grep -qxF "${INSTALL_DIR}/lib" "${YOMK_LDCONF_FILE}" 2>/dev/null; then
    echo "-- 注册动态库搜索路径: ${YOMK_LDCONF_FILE}"
    if ! echo "${INSTALL_DIR}/lib" | sudo tee -a "${YOMK_LDCONF_FILE}" >/dev/null; then
        echo "错误: 动态库搜索路径注册失败"
        cd "${_ORIG_DIR}"
        return 1
    fi
fi
# 刷新动态库缓存：新增的 so 不会自动进入 ld.so.cache，必须重新执行 ldconfig
echo "-- 刷新动态库缓存 (ldconfig)..."
sudo ldconfig
if [ $? -ne 0 ]; then
    echo "ldconfig 执行失败"
    cd "${_ORIG_DIR}"
    return 1
fi
fi

# 步骤 3/3: 编译示例程序（默认直接编译安装，随扩展一并安装到 ${INSTALL_DIR}/bin）
echo ""
echo "步骤 3/3: 编译示例程序"
mkdir -p "${EXAMPLES_BUILD_DIR}"
cd "${EXAMPLES_BUILD_DIR}" || return 1

cmake "${EXAMPLES_DIR}" -DCMAKE_PREFIX_PATH="${INSTALL_DIR};${YOMK_SERVER_PATH}" -DCMAKE_INSTALL_PREFIX="${INSTALL_DIR}" ${MULTI_CMAKE_ARGS}
if [ $? -ne 0 ]; then
    echo "示例程序 cmake 配置失败"
    cd "${_ORIG_DIR}"
    return 1
fi

${SUDO} cmake --build . --config Release --target install
if [ $? -ne 0 ]; then
    echo "示例程序编译失败"
    cd "${_ORIG_DIR}"
    return 1
fi

cd "${_ORIG_DIR}"

# 可选步骤: 编译 test 测试树（独立 CMake 工程，仅供开发验证，不安装）
if [ -n "${BUILD_TEST}" ]; then
    echo ""
    echo "可选步骤: 编译 test 测试树"
    mkdir -p "${TEST_BUILD_DIR}"
    cd "${TEST_BUILD_DIR}" || return 1

    cmake "${TEST_DIR}" -DCMAKE_PREFIX_PATH="${INSTALL_DIR};${YOMK_SERVER_PATH}" ${MULTI_CMAKE_ARGS}
    if [ $? -ne 0 ]; then
        echo "test cmake 配置失败"
        cd "${_ORIG_DIR}"
        return 1
    fi

    cmake --build . --config Release
    if [ $? -ne 0 ]; then
        echo "test 编译失败"
        cd "${_ORIG_DIR}"
        return 1
    fi

    cd "${_ORIG_DIR}"
    unset TEST_DIR TEST_BUILD_DIR
fi
unset BUILD_TEST
unset _ORIG_DIR

# ========== 安装结果 ==========
echo "==========================================="
echo " ${PROJECT_NAME} 扩展安装成功!"
echo "-------------------------------------------"
echo " 安装路径:       ${INSTALL_DIR}"
echo " YomkServer 路径: ${YOMK_SERVER_PATH}"
echo " 动态库缓存:"
ldconfig -p | grep -i "${PROJECT_NAME}" || true
echo " 示例程序列表（安装于 ${INSTALL_DIR}/bin）:"
for _BIN in "${INSTALL_DIR}"/bin/ExampleYomkDds* "${INSTALL_DIR}"/bin/ExampleRos2Interop* "${INSTALL_DIR}"/bin/yomkdds; do
    [ -x "${_BIN}" ] && echo "   - $(basename "${_BIN}")"
done
unset _BIN
echo " 可直接运行 ExampleYomkDdsTopic（发布订阅流程演示）/ ExampleYomkDdsTopicLoan（loan 借出机制演示）；"
echo " 示例程序 ExampleYomkDdsPub/ExampleYomkDdsSub 可另开两个终端分别运行观察跨进程发布/订阅；"
echo " 命令行工具 yomkdds 观察任意主题：yomkdds topic print <主题名>"
echo "==========================================="
echo "编译完成，扩展库已注册到系统动态库缓存，新开任意终端即可使用"
}

# 执行主流程并按执行方式传递退出码：source 模式用顶层 return（exit 会杀掉调用方交互
# shell）；bash 直接执行模式用 exit。两种模式下失败均以非零退出码中止，不再误报“编译完成”。
main
_RET=$?
(return 0) 2>/dev/null && return "${_RET}" || exit "${_RET}"
