# ============================================================
# Fast DDS 代目录解析模块（默认模式：按系统默认编译器探测）
#
# 行为（仅在未显式指定 YOMK_THIRD_PARTY_DIR 时介入）：
#   1. 探测系统默认编译器（g++ 优先，回退 clang++，与 AbiInfo 预选一致）
#   2. 取其实际版本（-dumpversion），映射代目录 thirdparty/<族>-<N>/
#   3. 代目录存在 → 采用（主库与 Fast DDS 严格同编译器）
#      不存在 → FATAL 终止并告知重编命令——不做回退混编：
#      跨编译器链接的产物在用户程序崩溃后无法定位责任方（gcc-11 依赖树
#      与 gcc-13 主库崩溃栈无法区分），必须同编译器
#
# 显式 -DYOMK_THIRD_PARTY_DIR=<路径> 恒优先（多编译器构建走 build_ubuntu.sh
# 的 --gcc/--clang，经 build_ubuntu.sh 传入该变量）。
#
# 用法（project() 之前 include，需在 CMAKE_PREFIX_PATH 净化之后）：
#   include(cmake/ResolveFastDdsGen.cmake)
#   list(PREPEND CMAKE_PREFIX_PATH "${THIRD_PARTY_DIR}/Fast-DDS-3.6.1/install")
# 可选注入：YOMK_THIRDPARTY_ROOT=<thirdparty 根目录>（默认 CMAKE_SOURCE_DIR/thirdparty；
#   测试树等子工程 include 时须显式注入仓库根的 thirdparty 路径）
# 产出变量：THIRD_PARTY_DIR（代目录根，如 thirdparty/gcc-11）
# ============================================================

if(NOT DEFINED YOMK_THIRDPARTY_ROOT)
    set(YOMK_THIRDPARTY_ROOT "${CMAKE_SOURCE_DIR}/thirdparty")
endif()

if(DEFINED YOMK_THIRD_PARTY_DIR)
    # 显式重定向恒优先（多编译器模式由 build_ubuntu.sh 注入）
    set(THIRD_PARTY_DIR "${YOMK_THIRD_PARTY_DIR}")
    return()
endif()

# 探测系统默认编译器（与 AbiInfo.cmake 预选规则一致：g++ 优先，回退 clang++）
find_program(YOMK_PROBE_GXX g++)
find_program(YOMK_PROBE_CLANGXX clang++)
if(YOMK_PROBE_GXX)
    set(YOMK_PROBE_BIN "${YOMK_PROBE_GXX}")
    set(YOMK_PROBE_FAMILY "gcc")
elseif(YOMK_PROBE_CLANGXX)
    set(YOMK_PROBE_BIN "${YOMK_PROBE_CLANGXX}")
    set(YOMK_PROBE_FAMILY "clang")
else()
    message(FATAL_ERROR
        "[YomkDds] 未找到 g++ 或 clang++，无法确定 Fast DDS 代目录。"
        "请先安装编译器（Ubuntu: sudo apt install g++）")
endif()

# 取实际版本号（-dumpversion：gcc-11+ 与 clang 均输出主版本号）
execute_process(
    COMMAND "${YOMK_PROBE_BIN}" -dumpversion
    OUTPUT_VARIABLE YOMK_PROBE_VER
    OUTPUT_STRIP_TRAILING_WHITESPACE
    RESULT_VARIABLE YOMK_PROBE_RC
)
if(NOT YOMK_PROBE_RC EQUAL 0 OR "${YOMK_PROBE_VER}" STREQUAL "")
    message(FATAL_ERROR
        "[YomkDds] 无法获取默认编译器版本（${YOMK_PROBE_BIN} -dumpversion 失败）")
endif()

set(YOMK_PROBE_GEN "${YOMK_PROBE_FAMILY}-${YOMK_PROBE_VER}")
set(YOMK_PROBE_GEN_DIR "${YOMK_THIRDPARTY_ROOT}/${YOMK_PROBE_GEN}")

if(EXISTS "${YOMK_PROBE_GEN_DIR}/Fast-DDS-3.6.1/install/lib/libfastdds.so")
    set(THIRD_PARTY_DIR "${YOMK_PROBE_GEN_DIR}")
    message(STATUS "[YomkDds] 默认编译器 ${YOMK_PROBE_BIN}（${YOMK_PROBE_VER}）→ Fast DDS 代目录: ${THIRD_PARTY_DIR}")
else()
    message(FATAL_ERROR
        "[YomkDds] Fast DDS 代目录缺失: thirdparty/${YOMK_PROBE_GEN}/"
        "（系统默认编译器 ${YOMK_PROBE_BIN} 版本 ${YOMK_PROBE_VER}）\n"
        "[YomkDds] 默认模式要求主库与 Fast DDS 严格同编译器（混编产物在用户程序崩溃后无法排查），不回退其他版本。\n"
        "[YomkDds] 解决（二选一）：\n"
        "[YomkDds]   1. 重编本编译器适配代: ./scripts/build_fastdds_3.6.1.sh --${YOMK_PROBE_FAMILY} ${YOMK_PROBE_VER} -o <仓库根>/thirdparty\n"
        "[YomkDds]   2. 多编译器模式显式构建: ./build_ubuntu.sh --${YOMK_PROBE_FAMILY} <已存在的代版本>（或 cmake 传 -DYOMK_THIRD_PARTY_DIR=<代目录>）\n"
        "[YomkDds] 详见 docs/manual/thirdparty-rebuild.md")
endif()

unset(YOMK_PROBE_GXX CACHE)
unset(YOMK_PROBE_CLANGXX CACHE)
unset(YOMK_PROBE_BIN)
unset(YOMK_PROBE_FAMILY)
unset(YOMK_PROBE_VER)
unset(YOMK_PROBE_RC)
unset(YOMK_PROBE_GEN)
unset(YOMK_PROBE_GEN_DIR)
