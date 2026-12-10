# YomkDds 扩展

基于 [YomkServer](https://github.com/Solitude-5309/YomkServer) 框架的 DDS 分布式通信扩展，集成 Fast DDS 提供分布式发布订阅能力，配套类型无关的域内调试工具与 mcap 格式 Bag 录制回放。

> **适用 YomkServer ≥ 3.9.0**（verified 2026-12-02；由 `cmake/YomkServerVersionCheck.cmake` 在 configure 阶段强制：版本过低直接报错终止）。
>
> **前置条件**：Ubuntu 22.04、C++17 编译器、CMake ≥ 3.14、YomkServer 已安装且环境变量 `YOMK_PREFIX_PATH` 已指向安装路径（由框架 `build_ubuntu.sh` 安装时自动配置）；`sudo` 仅安装阶段需要（写 `/etc/ld.so.conf.d/yomk.conf` 与 `ldconfig`）。
>
> **编译器适配**：GCC 9-13 / Clang 11-15 十代实测通过（构建 + 全量测试 22/22 + ROS2 互通），`./build_ubuntu.sh --gcc 11` / `--clang 15` 分代构建；仓库自带 gcc-11 预编译基线，默认模式自动匹配系统默认编译器对应代（缺失时按报错重编，不回退混编）。详见 [环境搭建与编译安装](docs/manual/setup-and-build.md)。

## 1 文档

完整文档位于 [docs/](docs/README.md)（文档中心：体系说明 + 总导航），分两大册：

| 册 | 入口 | 内容 |
|---|---|---|
| 功能文档 | [docs/features/README.md](docs/features/README.md) | YomkDds 提供哪些功能：能力清单、参数约束、错误与边界行为 |
| 用户使用手册 | [docs/manual/README.md](docs/manual/README.md) | 手把手教程：环境搭建、快速开始、进阶主题、CLI 工具手册 |

全部小文档索引：

| 功能文档（features/） | 用户使用手册（manual/） |
|---|---|
| [核心通信](docs/features/core-communication.md) | [环境搭建与编译安装](docs/manual/setup-and-build.md) |
| [Loan 借出零拷贝](docs/features/loan-zero-copy.md) | [快速开始](docs/manual/quick-start.md) |
| [QoS 配置](docs/features/qos-profiles.md) | [发布订阅进阶教程](docs/manual/pub-sub-tutorial.md) |
| [发现服务器](docs/features/discovery-server.md) | [Loan 零拷贝教程](docs/manual/loan-tutorial.md) |
| [XML profiles 配置](docs/features/xml-profiles.md) | [QoS 配置教程](docs/manual/qos-tutorial.md) |
| [ROS2 互通](docs/features/ros2-interop.md) | [发现服务器与跨域互通教程](docs/manual/discovery-server-tutorial.md) |
| [调试服务](docs/features/debug-service.md) | [XML profiles 配置教程](docs/manual/xml-profiles-tutorial.md) |
| [Bag 录制/回放](docs/features/bag-service.md) | [ROS2 互通教程](docs/manual/ros2-interop-tutorial.md) |
| | [yomkdds 观察手册](docs/manual/cli-observe-handbook.md) |
| | [yomkdds 发布与内省手册](docs/manual/cli-publish-handbook.md) |
| | [Bag 录制回放手册](docs/manual/bag-handbook.md) |
| | [环境变量与公共配置参考](docs/manual/env-vars-reference.md) |
| | [第三方库源码重建](docs/manual/thirdparty-rebuild.md) |

## 2 核心特性

- **分布式发布订阅**：每节点一个独立 DDS 参与者，注册发布/订阅主题、同步发布、回调消费
- **Loan 借出零拷贝**：plain 类型借出 writer 池内样本直接填值发布，免序列化
- **QoS 可配**：`DDSQosProfile` 8 项独立设置 + ROS2 预置底座（含 ROS2 互通）
- **发现服务器**：UDP/TCP 双通道直配（CLIENT 协议），支持跨域互通与 XML profiles 叠加
- **XML profiles**：`yomk::dds().load_cfg()` 三级提取链（节点名精确匹配 → 默认档兜底 → 默认底座）
- **ROS2 互通**：set_name 类型名直改，与 ROS2 节点就同名类型互相收发
- **类型无关调试**：`yomkdds` CLI 与 `yomk::dds().debug()` 链式 API 观察任意 DDS 域（无需 IDL 生成代码）：主题观察/频率测量、主题与节点详情、类型内省、JSON 载荷发布
- **Bag 录制回放**：mcap 格式录制（分片/缓存/暂停/通配）、元信息、重建索引、转换、按时间轴回放

## 3 API 速览

用户经 `yomk::dds()` 链式 API 调用三个服务域：核心通信、调试与 Bag（节点生命周期、录制、转换、元信息/重建索引与回放），全部入口定义于 `include/dds/YomkDdsAPI.h`，完整参数与约束见对应功能文档。服务端点路由采用 snake_case 端点名（如 `/YomkDdsHandler/get_version`），为本扩展既定风格。

对外头文件按标准扩展四件套组织（安装后统一 `<yomk/dds/...>` 引用）：`YomkDdsUrl.h`（`yomk::url::dds` 命名空间 URL 常量，请求链一律引用常量不裸写字面量）、`YomkDdsPayload.h`（扩展专属载荷 `yomk::payload::dds`：请求/响应结构、回调类型、QoS 描述与公共配置辅助）、`YomkDdsMsg.h`（消息包：全部 `YOMK_DEFINE_MSG_NS` 集中声明，生成 `yomk::msgs::dds::Xxx`；用户 DDS 载荷为 IDL 生成类型，独立入口 `<yomk/dds_idl/std_msgs.hpp>`）、`YomkDdsAPI.h`（链式 Api 入口，本节内容）。

> 除链式 `loan()`（返回值即借出样本指针，判空即失败判定）外，核心通信链式终结均返回 `yomk::payload::Response`，调用后须判 `status == yomk::payload::ResStatus::Succeeded`；失败时可读 `msg` 获取错误信息。

**核心通信（YomkDdsHandler）** — 详见 [功能文档：核心通信](docs/features/core-communication.md)：

| 链式 API | 简述 |
|---|---|
| `yomk::dds().version()` | 版本查询（Response 携带 String 版本串，解包/打印由调用方处理） |
| `yomk::dds().xml(xmlPath).load_cfg() / yomk::dds().load_cfg()` | 加载 Fast DDS XML profiles 文件（详见 [xml-profiles](docs/features/xml-profiles.md)） |
| `yomk::dds().node(nodeName)[.domain(domainId)][.udp_ds/.tcp_ds(locator)].create()` | 创建节点（详见 [discovery-server](docs/features/discovery-server.md)） |
| `yomk::dds().node(nodeName).remove()` | 删除节点 |
| `yomk::dds().node(nodeName).topic(topicName).type(type)[.qos(qos)].create_pub()` | 注册发布主题（qos 详见 [qos-profiles](docs/features/qos-profiles.md)） |
| `yomk::dds().node(nodeName).topic(topicName).type(type).sub_cb(callback)[.qos(qos)].create_sub()` | 注册订阅主题 |
| `yomk::dds().node(nodeName).topic(topicName).data(data).publish()` | 发布数据 |
| `yomk::dds().node(nodeName).topic(topicName).loan()` | 借出发送缓冲，返回值判空即失败判定（详见 [loan-zero-copy](docs/features/loan-zero-copy.md)） |
| `yomk::dds().node(nodeName).topic(topicName).sample(sample).return_loan()` | 归还未发布的借出缓冲 |

**调试服务（YomkDdsDebugHandler）** — 详见 [功能文档：调试服务](docs/features/debug-service.md)，等价 CLI 见 `yomkdds` 命令：

| 入口 | 简述 |
|---|---|
| `yomk::dds().debug()[.domain(domainId)][.udp_ds/.tcp_ds(locator)].create()` | 创建调试节点（单节点模型） |
| `yomk::dds().debug().topic(topicName).out_cb(cb)[.qos(qos)].print()` | 登记调试主题（消息文本逐条投递回调） |
| `yomk::dds().debug()[.rounds(n)][.interval(ms)].topics()` | 列出域内主题（返回结构化 `TopicInfoList`：主题名/类型名/收发计数/逐端点 GUID 与 QoS） |
| `yomk::dds().debug().topic(topicName)[.rounds(n)][.interval(ms)].info()` | 查询主题详情（返回单个 `TopicInfo`，字段与 `topics()` 单项同构） |
| `yomk::dds().debug()[.rounds(n)][.interval(ms)].nodes()` | 列出域内节点 |
| `yomk::dds().debug().node(nodeName)[.rounds(n)][.interval(ms)].info()` | 查询节点发布/订阅清单（返回结构化 `NodeInfo`：节点名 + `publishers`/`subscribers` 端点清单，按 (主题名, 类型名) 排序） |
| `yomk::dds().debug().type(typeName)[.rounds(n)][.interval(ms)].find_topics()` | 按数据类型反查主题 |
| `yomk::dds().debug().type(typeName)[.rounds(n)][.interval(ms)].interface_show()` | 按类型名查询类型结构（返回结构化 `InterfaceInfo`：root 成员表 + struct 依赖闭包，拓扑序） |
| `yomk::dds().debug()[.rounds(n)][.interval(ms)].interfaces()` | 列出全部类型名 |
| `yomk::dds().debug().topic(topicName)[.rounds(n)][.interval(ms)].pub_example()` | 查询主题发布示例（返回结构化 `TopicExampleInfo`：主题名/类型名/`InterfaceInfo` 反射树/JSON 默认值模板） |
| `yomk::dds().debug().topic(topicName)[.rounds(n)][.interval(ms)].sample_to_json()` | 查询消息描述（返回结构化 `TopicMessageInfo`：主题名/类型名/紧凑 JSON 样本） |
| `yomk::dds().debug().topic(topicName).payload(json)[.repeat(ms)][.required(n)][.max_times(n)][.qos(qos)].publish()` | 发布 JSON 载荷消息（返回结构化 `TopicPublishInfo`：主题名/已发条数/失败计数；支持持续发布/条数上限/QoS 累积） |
| `yomk::dds().debug().stop_pub()` | 停止持续发布（协议级控制：`publish()` 阻塞期间仍可调用，远端前端/另一进程经客户端链路同样可用） |
| `yomk::dds().debug().quit()` | 退出调试（删除调试节点） |

**Bag 服务（YomkDdsBagHandler）** — 详见 [功能文档：Bag 录制/回放](docs/features/bag-service.md)：

| 入口 | 简述 |
|---|---|
| `yomk::dds().bag()[.domain(domainId)][.udp_ds/.tcp_ds(locator)].create()` | 创建 bag 节点（单节点模型） |
| `yomk::dds().bag().quit()` | 删除 bag 节点并销毁其全部 DDS 实体 |
| `yomk::dds().bag().topics({...})[.out_dir(dir)][.max_size(bytes)][.max_duration(sec)][.cache(bytes)].start_record()` | 录制主题列表为 mcap bag（长驻阻塞至 Ctrl+C；返回结构化 `RecordResult`） |
| `yomk::dds().bag().dir(bagDir).info()` | 查看 bag 元信息（纯文件操作，无须 bag 节点；返回结构化 `BagInfo`） |
| `yomk::dds().bag().dir(bagDir).reindex()` | 从 mcap 分片重建 metadata.json（纯文件操作） |
| `yomk::dds().bag().in_bags({...}).out_cfg(path).convert()` | 按配置过滤/裁剪/归并转换 bag（纯文件操作；返回结构化 `ConvertResult`） |
| `yomk::dds().bag().dir(bagDir)[.rate(r)][.topics({...})][.loop()][.offset(sec)][.delay(sec)][.wait_acked(ms)][.remaps({...})][.read_ahead(n)][.qos_file(path)].start_play()` | 按录制时间轴回放 bag（须先自建 bag 节点；CLI `bag play` 自动建删；返回结构化 `PlayResult`） |
| `yomk::dds().bag().stop_record()/pause_record()/resume_record()/stop_play()/pause_play()/resume_play()/set_play_rate(r)` | 运行中控制（协议级：`/start_record`、`/start_play` 持锁长驻阻塞期间仍可调用，远端前端/另一进程经客户端链路同样可用；同进程等价于直调 `yomk::ctrl::dds` 控制面标志） |

安装后可直接运行的 CLI 工具 **`yomkdds`**（位于 `<安装路径>/bin`）：`topic print/list/info/type/find/hz/pub`、`interface show/list`、`node list/info`、`bag record/info/reindex/convert/play`，用法见 [yomkdds 观察手册](docs/manual/cli-observe-handbook.md) 与 [yomkdds 发布与内省手册](docs/manual/cli-publish-handbook.md)。

## 4 快速开始

1. **编译安装**（交互式脚本：依赖检测 → 主库 → msg 类型库 → 示例程序 → 动态库注册）：

```bash
source build_ubuntu.sh
```

详见 [docs/manual/setup-and-build.md](docs/manual/setup-and-build.md)。

2. **跑通第一个发布订阅**（安装后可直接运行示例，或照教程写第一个程序）：

```bash
<安装路径>/bin/ExampleYomkDdsTopic
```

详见 [docs/manual/quick-start.md](docs/manual/quick-start.md)。

3. **观察域内状态 / 按需进阶**：`yomkdds topic list` 查看域内主题（详见 [cli-observe-handbook](docs/manual/cli-observe-handbook.md)）；跨域互通、QoS、Loan、ROS2 互通、Bag 录制回放按 [docs/manual/README.md](docs/manual/README.md) 场景导航进入对应教程。

4. **下游工程引用本扩展**（完整最小示例，复制即可编译运行；完整发布订阅教程见 [quick-start.md](docs/manual/quick-start.md)）：

`CMakeLists.txt`：

```cmake
cmake_minimum_required(VERSION 3.14)
project(my_app CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(YomkServer REQUIRED)
find_package(YomkDds REQUIRED)
add_executable(my_app main.cpp)
target_link_libraries(my_app PRIVATE YomkDds::YomkDds YomkServer::YomkServer)
```

`main.cpp`：

```cpp
#include <yomk/server/YomkServerApi.h>
#include <yomk/log/YomkLoggerApi.h>
#include <yomk/dds/YomkDdsAPI.h>
#include <iostream>

int main()
{
    yomk::server().init();
    yomk::server().srv<YomkDdsHandler>().create();  // 启动 YomkDds 核心通信服务
    auto resp = yomk::dds().version();               // 链式版本查询
    if (resp.status == yomk::payload::ResStatus::Succeeded)
    {
        auto ver = yomk::msgs::unpack<yomk::msgs::String>(resp.data);
        std::cout << "YomkDds " << (ver ? ver->d : "(unpack failed)") << std::endl;
    }
    yomk::dds().node("demo").create();               // 创建 DDS 节点（每节点一个独立参与者）
    yomk::dds().node("demo").remove();               // 退出前删除节点
    return 0;
}
```

configure+build（include 根由导出 target 统一提供，无需额外 include 路径）：

```bash
cmake -S . -B build -DCMAKE_PREFIX_PATH="$YOMK_PREFIX_PATH" && cmake --build build -j
```

## 5 测试

### 5.1 编译测试

测试树（`test/`）为独立 CMake 工程，只测 YomkDds 自有源码（`src/`、`include/`），第三方（FastDDS / YomkServer / std_msgs）仅链接不插桩：

```bash
cmake -S test -B build/test -DCMAKE_PREFIX_PATH="${YOMK_PREFIX_PATH:-/opt/yomk}"
cmake --build build/test -j
```

构建产物为 22 个测试可执行（位于 `build/test/harness/`、`build/test/yomk_dds_handler/`、`build/test/fast_dds_debug_node/`、`build/test/yomk_dds_debug_handler/`、`build/test/yomk_dds_bag_handler/`、`build/test/fast_dds_bag_node/`）：

> 另有 `build/test/ros2_interop/` 下的 `TestRos2InteropPub` / `TestRos2InteropSub` 两个 ROS2 真机互通判定程序，不注册 CTest，由 `./test/run_ros2_interop.sh` 手动驱动（详见 [ros2-interop.md](docs/features/ros2-interop.md)）。

| 模块 | 测试目标 |
|---|---|
| Harness (1) | TestHarnessSmoke（零 DDS 基座自检） |
| YomkDdsHandler (10) | TestYomkDdsHandlerContract、TestYomkDdsHandlerLifecycle、TestYomkDdsNodeLifecycle、TestYomkDdsSetNaming、TestYomkDdsTopic、TestYomkDdsLoan、TestYomkDdsTypes、TestYomkDdsConcurrency、TestYomkDdsStressSerial、TestYomkDdsStressConcurrent |
| FastDDSDebugNode (1) | TestFastDDSDebugNode（节点层守卫 + 发现→动态类型→订阅→JSON 输出端到端） |
| YomkDdsDebugHandler (2) | TestYomkDdsDebugHandlerContract（DDS-free 契约）、TestYomkDdsDebugHandlerLifecycle（真实 DDS 生命周期） |
| YomkDdsBagHandler (2) | TestYomkDdsBagHandlerContract（DDS-free 契约）、TestYomkDdsBagHandlerLifecycle（真实 DDS 录制生命周期） |
| FastDDSBagNode (6) | TestFastDDSBagNodeValidation（启动校验与输入校验分支，含通配展开判定）、TestFastDDSBagNodeRecord（发布→录制→Ctrl+C 收尾→落盘断言端到端，含通配模式录制）、TestFastDDSBagNodeInfo（bag info 静态函数直测）、TestFastDDSBagNodeReindex（bag reindex 静态函数直测）、TestFastDDSBagNodeConvert（bag convert 静态函数直测）、TestFastDDSBagNodePlay（节点层回放端到端） |

可选构建开关（CMake cache 变量）：

- `-DYOMKDDS_TEST_SANITIZER=off/asan/tsan`：对自有源码插桩 sanitizer（默认 `off`；tsan 模式经 `setarch -R` 启动以兼容高 ASLR 内核）
- `-DSTRESS_ITERS=5000 -DSTRESS_CYCLES=30`：压测规模（编译期旋钮，闭环规模 100000/50）

### 5.2 一键运行全量测试

```bash
./test/run_tests.sh                # 全量运行（含 2 个 stress，编译期规模 5000/30）
./test/run_tests.sh --skip-stress  # 快速冒烟（跳过 2 个 stress）
./test/run_tests.sh --full         # 闭环规模：自动重配+重编 stress（100000/50）后全量运行
./test/run_tests.sh --bin DIR      # 指定测试可执行根目录（默认 build/test，自动定位子目录）
./test/run_tests.sh --timeout N    # 单测试超时秒数（默认 300；stress 默认 1800）
./test/run_tests.sh --sanitizer asan,tsan  # 插桩全量回归：asan、tsan 各一轮顺序执行
```

运行器行为：失败即停（含 SHM 残留复查）、日志落盘 `test/test_logs/<时间戳>/`、每测试独立临时目录运行、`timeout` 超时保护、sanitizer 插桩回归（suppressions 分别经 `LSAN_OPTIONS=test/harness/lsan.supp` 与 `TSAN_OPTIONS=test/harness/tsan.supp`，tsan 轮以 `setarch -R` 禁用 ASLR 包裹运行）。

### 5.3 单独运行与压测规模

每个测试为独立可执行（纯 `main()` + `CHECK` 断言，返回 0 = 全部通过），可直接单独运行：

```bash
./build/test/yomk_dds_handler/TestYomkDdsTopic
```

2 个 stress 测试的规模是**编译期**旋钮，由 CMake 变量 `STRESS_ITERS` / `STRESS_CYCLES` 注入（缺省 5000/30，闭环规模 100000/50），`./test/run_tests.sh --full` 会自动重配+重编后全量运行。

## 6 开发状态

- ✅ 基础框架搭建完成
- ✅ CMake 构建系统集成
- ✅ FastDDS 集成（FastDDSNode 发布订阅）
- ✅ YomkDdsHandler DDS 接口（节点管理/主题注册/发布）
- ✅ Loan 借出机制（订阅端透明自动切换，发布端 loan/discard 接口）
- ✅ 跨进程通信验证（ExampleYomkDdsPub/ExampleYomkDdsSub 双进程示例）
- ✅ 类型无关调试（FastDDSDebugNode + YomkDdsDebugHandler + yomkdds 命令行工具）
- 🚧 更多数据类型支持

## 7 License

MIT License - 详见 [LICENSE](LICENSE)

## 8 链接

- [YomkServer 官方仓库](https://github.com/Solitude-5309/YomkServer)
