cmake_minimum_required(VERSION 3.14)

# 编译器预选模块：g++ 优先，回退 clang++（必须在 project() 之前 include）
include(cmake/AbiInfo.cmake)
# YomkServer 版本检测模块：find_package(YomkServer) 之后调用 yomk_server_version_check()
include(cmake/YomkServerVersionCheck.cmake)

project(YomkDds VERSION 2.8.15 LANGUAGES CXX)

# 依赖解析环境净化（防 ROS 泄漏）：
# - 机器装有 ROS（/opt/ros/humble/bin 在 PATH 中，CMake 会从 PATH 推导前缀），
#   旧版 fastcdr 1.x / foonathan_memory 可能抢先命中，与安装态 fastdds 3.x 的
#   fastcdr 2.x 混载导致运行期崩溃；
# - 关闭 CMake 用户/系统包注册表，屏蔽 /opt/ros 前缀；
# - thirdparty 安装树（Fast-DDS 自带 fastcdr/foonathan）优先，缺失时兜底
#   YOMK_PREFIX_PATH 安装态（fastcdr/foonathan 与 fastdds 同树，保证单版本）
set(CMAKE_FIND_USE_PACKAGE_REGISTRY OFF)
set(CMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY OFF)
file(GLOB _ROS_PREFIXES LIST_DIRECTORIES true "/opt/ros/*")
if(_ROS_PREFIXES)
    set(CMAKE_IGNORE_PREFIX_PATH ${_ROS_PREFIXES})
endif()
unset(_ROS_PREFIXES)
if(DEFINED ENV{YOMK_PREFIX_PATH})
    list(PREPEND CMAKE_PREFIX_PATH "$ENV{YOMK_PREFIX_PATH}")
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# ABI 环境指纹：采集/打印编译环境信息并生成 abi_report.txt（project() 之后才可调用）
yomk_abi_report()
# compile_commands.json 导出到源码根目录，供 clangd 使用：
# 构建目录可任意（仓库外亦可），避免用户因 build 目录位置不同而 IDE 解析失败
add_custom_target(export_compile_commands ALL
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        ${CMAKE_BINARY_DIR}/compile_commands.json
        ${CMAKE_SOURCE_DIR}/compile_commands.json
)

find_package(YomkServer REQUIRED)
# 版本检测：YomkDds 要求 YomkServer 3.9.0 及以上，版本过低直接报错终止配置
yomk_server_version_check()
message(STATUS "YomkServer version: ${YomkServer_VERSION}")  
message(STATUS "YomkServer include dirs: ${YomkServer_INCLUDE_DIRS}")  
message(STATUS "YomkServer lib dir: ${YomkServer_LIB_DIR}")  
message(STATUS "YomkServer libraries: ${YomkServer_LIBRARIES}") 
include_directories(${YomkServer_INCLUDE_DIRS})
link_directories(${YomkServer_LIB_DIR})

# Set third-party directory
# 默认模式按系统默认编译器探测代目录（thirdparty/<族>-<N>/，见 ResolveFastDdsGen.cmake）；
# 仓库自带 gcc-11 代基线；-DYOMK_THIRD_PARTY_DIR=<路径> 恒优先（多编译器构建注入）
include(cmake/ResolveFastDdsGen.cmake)
# PREPEND 保留上面的 YOMK_PREFIX_PATH 兜底（thirdparty 缺失时依赖安装态）
list(PREPEND CMAKE_PREFIX_PATH "${THIRD_PARTY_DIR}/Fast-DDS-3.6.1/install")
find_package(fastdds 3 REQUIRED)

include_directories(${CMAKE_CURRENT_SOURCE_DIR}/include/dds)

# 编译为动态库
add_library(${PROJECT_NAME} SHARED
    src/YomkDdsHandler.cpp
    src/YomkDdsDebugHandler.cpp
    src/FastDDSNode.cpp
    src/FastDDSDebugNode.cpp
    src/YomkDdsBagHandler.cpp
    src/FastDDSBagNode.cpp
)
target_link_libraries(${PROJECT_NAME} PRIVATE YomkServer::YomkServer)
# fastdds：find_package(fastdds 3) 定义的 IMPORTED target 实名即裸名 fastdds（Fast DDS 3.6.1
# 无命名空间形态；target 自带 INTERFACE include 根与 fastcdr/foonathan_memory 依赖链），
# 同名引用解析为 target 而非 -l 库名；下游经 ProjectConfig.cmake.in 的 find_dependency(fastdds)
# 加载同名导入 target 后按同机制解析，无第二安装态
target_link_libraries(${PROJECT_NAME} PUBLIC fastdds)
# MC9：版本号对象宏改名 YOMKDDS_VERSION→YOMKDDS_VERSION_STRING，消除与 YomkDdsAPI.h 公共 API 宏
# YOMKDDS_VERSION() 的同名冲突（clang-tidy 报 clang-diagnostic-macro-redefined）。
target_compile_definitions(${PROJECT_NAME} PRIVATE YOMKDDS_VERSION_STRING="${PROJECT_VERSION}")
# bag record：vendored mcap 头库（仅 FastDDSBagNode.cpp 定义 MCAP_IMPLEMENTATION，其余 TU 只
# include 头链接库内实现）；压缩算法禁用 LZ4/ZSTD（ZSTD 依赖缺失，LZ4 无需求，
# 未定义 MCAP_COMPRESSION_NO_ZSTD 时 mcap 头文件内直接编译报错）
target_include_directories(${PROJECT_NAME} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/thirdparty/mcap/include)
target_compile_definitions(${PROJECT_NAME} PRIVATE MCAP_COMPRESSION_NO_LZ4 MCAP_COMPRESSION_NO_ZSTD)
# metadata.json：vendored nlohmann json 头库（纯 header-only 无需实现宏），FastDDSBagNode.cpp
# 组装 bag 元信息使用
target_include_directories(${PROJECT_NAME} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/thirdparty/nlohmann_json/include)

# 安装规则
# 对齐 YomkServer template/extension：源码树 include/dds/ 分域携带扩展名层级，DESTINATION 固定
# include/yomk（头文件物理安装位置 include/yomk/dds/），对外引用统一 <yomk/dds/...>，
# 导出 target 与 YomkServer::YomkServer 共用同一 include 根
set(INCLUDE_INSTALL_DIR "include")
set(LIB_INSTALL_DIR "lib")

install(TARGETS ${PROJECT_NAME}
    EXPORT ${PROJECT_NAME}Targets
    LIBRARY DESTINATION ${LIB_INSTALL_DIR}
    INCLUDES DESTINATION ${INCLUDE_INSTALL_DIR}
)
install(DIRECTORY include/ DESTINATION include/yomk)

# ABI 环境指纹：随库安装，供下游比对编译环境
install(FILES ${CMAKE_BINARY_DIR}/abi_report.txt
        DESTINATION share/${PROJECT_NAME})

# CMake export 导出配置
include(CMakePackageConfigHelpers)

install(EXPORT ${PROJECT_NAME}Targets
    FILE ${PROJECT_NAME}Targets.cmake
    NAMESPACE ${PROJECT_NAME}::
    DESTINATION lib/cmake/${PROJECT_NAME}
)

configure_package_config_file(
    "${CMAKE_CURRENT_SOURCE_DIR}/cmake/ProjectConfig.cmake.in"
    "${CMAKE_CURRENT_BINARY_DIR}/${PROJECT_NAME}Config.cmake"
    INSTALL_DESTINATION lib/cmake/${PROJECT_NAME}
    PATH_VARS INCLUDE_INSTALL_DIR LIB_INSTALL_DIR
)

write_basic_package_version_file(
    "${CMAKE_CURRENT_BINARY_DIR}/${PROJECT_NAME}ConfigVersion.cmake"
    VERSION ${PROJECT_VERSION}
    COMPATIBILITY SameMajorVersion
)

install(FILES
    "${CMAKE_CURRENT_BINARY_DIR}/${PROJECT_NAME}Config.cmake"
    "${CMAKE_CURRENT_BINARY_DIR}/${PROJECT_NAME}ConfigVersion.cmake"
    DESTINATION lib/cmake/${PROJECT_NAME}
)

# msg 类型 C++ 头文件/库不再由本工程编译安装：改由 scripts/yomkdds_build_idl.sh 编译
# idl/std_msgs.idl 生成并安装（C++ 头文件落 include/yomk/dds_idl/，库落 lib/）

# 随库安装第三方基线：gcc-11 代（仓库内唯一预编译代）
# USE_SOURCE_PERMISSIONS：保留源树执行位（bin/fastdds、fast-discovery-server 等
# CLI 包装脚本与可执行文件），缺省时 install(DIRECTORY) 一律落 644 致 CLI 无法执行
install(DIRECTORY thirdparty/gcc-11/Fast-DDS-3.6.1/install/
    DESTINATION .
    USE_SOURCE_PERMISSIONS
)

install(DIRECTORY thirdparty/gcc-11/Fast-DDS-python-2.6.1/install/
    DESTINATION .
    USE_SOURCE_PERMISSIONS
)

install(DIRECTORY thirdparty/gcc-11/Fast-DDS-Gen-4.3.0/
    DESTINATION .
    USE_SOURCE_PERMISSIONS
)

# IDL 类型一键安装脚本随库装入 <prefix>/bin（与安装树内 fastddsgen 配套：
# 脚本经 -p 前缀/YOMK_PREFIX_PATH 查找安装树内生成工具，部署机无源码树亦可安装自定义类型）
install(PROGRAMS scripts/yomkdds_build_idl.sh
    DESTINATION bin
)
