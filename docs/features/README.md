# 功能文档

本册回答一个问题：**YomkDds 提供哪些功能，每个功能的能力边界与参数约束是什么**。

- 想知道「怎么一步步用」，请转到[用户使用手册册](../manual/README.md)
- 本册的阅读方式：从「功能全景」找到能力条目 → 进入对应小文档查「能力清单 / 参数与约束 / 错误与边界行为」

## 一、功能全景

YomkDds 是 [YomkServer](https://github.com/Solitude-5309/YomkServer) 框架的 DDS 分布式通信扩展，集成 Fast DDS 提供分布式发布订阅能力。用户经 YomkDds API 操作三个服务域（核心通信为 `yomk::dds()` 链式），另有 `yomkdds` 命令行工具以 CLI 形式覆盖调试与 Bag 大部分能力：

```mermaid
flowchart LR
    U["用户程序 / 终端"]

    subgraph YomkDds["YomkDds API（经 YomkServer 服务注册）"]
        S1["YomkDdsHandler<br>核心通信"]
        S2["YomkDdsDebugHandler<br>调试服务"]
        S3["YomkDdsBagHandler<br>Bag 服务"]
    end

    CLI["yomkdds 命令行工具"]

    S1 --> D["Fast DDS<br>（节点 / DataWriter / DataReader）"]
    S2 --> D
    S3 --> D
    CLI --> S2
    CLI --> S3
    D --> N["DDS 域内其他参与者<br>（YomkDds / ROS2 / 任意 DDS 程序）"]
```

三个服务域与 CLI 的职责划分：

| 服务域 | 职责 | API 入口 | CLI 覆盖 |
|---|---|---|---|
| YomkDdsHandler | 节点生命周期、主题注册、发布订阅、Loan、XML 加载 | `yomk::dds()` 链式 | 不覆盖（编程能力） |
| YomkDdsDebugHandler | 类型无关的域内观察（主题/节点/类型/端点）与 JSON 载荷发布 | `yomk::dds().debug()` 链式面 | `yomkdds topic/node/interface` 全部覆盖 |
| YomkDdsBagHandler | mcap 格式录制、元信息、重建索引、转换、回放 | `yomk::dds().bag()` 链式全分面（建删/录制/转换/元信息/回放） | `yomkdds bag` 全部覆盖（record/play 由 CLI 自动建删 bag 节点） |

> 命名说明：三个套件的实现类为 `YomkDdsHandler` / `YomkDdsDebugHandler` / `YomkDdsBagHandler`，均继承 `YomkService` 并各自注册独立请求路由。

> 除链式 `loan()`（返回值即借出样本指针，判空即失败判定）外，核心通信链式终结均返回 `yomk::payload::Response`，调用后须判 `status == yomk::payload::ResStatus::Succeeded`；失败时可读 `msg` 获取错误信息。

## 二、功能速查矩阵

| 功能域 | 能力 | 链式 API | yomkdds CLI | 详见 |
|---|---|---|---|---|
| 核心通信 | 版本查询 | `yomk::dds().version()` | — | [core-communication.md](./core-communication.md) |
| 核心通信 | 加载 XML profiles | `yomk::dds().xml(xmlPath).load_cfg()` | — | [xml-profiles.md](./xml-profiles.md) |
| 核心通信 | 创建/删除节点 | `yomk::dds().node(nodeName).create()` / `...node(nodeName).remove()` | — | [core-communication.md](./core-communication.md) |
| 核心通信 | 注册发布/订阅主题 | `yomk::dds().node(...).topic(...).type(...).create_pub() / ...create_sub()` | — | [core-communication.md](./core-communication.md) |
| 核心通信 | 发布消息 | `yomk::dds().node(...).topic(...).data(...).publish()` | — | [core-communication.md](./core-communication.md) |
| 核心通信 | Loan 借出零拷贝发布 | `yomk::dds().node(...).topic(...).loan()` / `...sample(...).return_loan()` | — | [loan-zero-copy.md](./loan-zero-copy.md) |
| QoS | 端点 QoS 描述（8 项 + ROS2 底座） | `DDSQosProfile`（qos() 累积器） | `--qos-ros` / `--qos-*` / `--qos-file` | [qos-profiles.md](./qos-profiles.md) |
| 发现 | 发现服务器 UDP/TCP 直配 | `yomk::dds().node(...)`/`.debug()`/`.bag()` 直配累积器 | 发现服务器三环境变量 | [discovery-server.md](./discovery-server.md) |
| 发现 | XML profiles 三级提取链 | `yomk::dds().xml(xmlPath).load_cfg()` | — | [xml-profiles.md](./xml-profiles.md) |
| 互通 | 与 ROS2 收发同类型消息 | set_name 类型名直改（编程约定） | — | [ros2-interop.md](./ros2-interop.md) |
| 调试 | 创建/删除调试节点 | `yomk::dds().debug()[.domain/.udp_ds/.tcp_ds()].create()` / `yomk::dds().debug().quit()` | — | [debug-service.md](./debug-service.md) |
| 调试 | 主题消息观察 / 频率测量 | `yomk::dds().debug().topic(name).out_cb(cb).print()` | `topic print` / `topic hz` | [debug-service.md](./debug-service.md) |
| 调试 | 列出主题与节点 | `yomk::dds().debug().topics()`（结构化 `TopicInfoList`）/ `yomk::dds().debug().nodes()` / `.node(name).info()`（结构化 `NodeInfo`） | `topic list [-t] [-v]` / `node list` / `node info` | [debug-service.md](./debug-service.md) |
| 调试 | 主题详情（类型、计数、端点、GUID、QoS） | `yomk::dds().debug().topic(name).info()`（结构化 `TopicInfo`） | `topic info [-v]` | [debug-service.md](./debug-service.md) |
| 调试 | 按类型反查主题 | `yomk::dds().debug().type(name).find_topics()` | `topic type` / `topic find` | [debug-service.md](./debug-service.md) |
| 调试 | 类型内省（成员表与依赖闭包） | `yomk::dds().debug().type(name).interface_show()`（结构化 `InterfaceInfo`）/ `yomk::dds().debug().interfaces()` | `interface show` / `interface list` | [debug-service.md](./debug-service.md) |
| 调试 | 发布示例与 JSON 载荷发布 | `yomk::dds().debug().topic(name).pub_example()` / `.sample_to_json()` / `.payload(json)….publish()`（返回结构化 `TopicExampleInfo` / `TopicMessageInfo` / `TopicPublishInfo`） | `topic pub` | [debug-service.md](./debug-service.md) |
| 调试 | 持续发布停止（协议级控制） | `yomk::dds().debug().stop_pub()`（`publish()` 阻塞期间仍可调用，远端可调） | Ctrl+C / — | [debug-service.md](./debug-service.md) |
| Bag | 创建/删除 bag 节点 | `yomk::dds().bag()[.domain/.udp_ds/.tcp_ds()].create()` / `yomk::dds().bag().quit()` | —（CLI 自动建删） | [bag-service.md](./bag-service.md) |
| Bag | 录制到 mcap（分片/缓存/暂停/通配） | `yomk::dds().bag().topics({...})….start_record()`（结构化 `RecordResult`） | `bag record` | [bag-service.md](./bag-service.md) |
| Bag | 查看 bag 元信息 | `yomk::dds().bag().dir(bagDir).info()`（结构化 `BagInfo`） | `bag info` | [bag-service.md](./bag-service.md) |
| Bag | 重建 bag 元信息 | `yomk::dds().bag().dir(bagDir).reindex()` | `bag reindex` | [bag-service.md](./bag-service.md) |
| Bag | 转换 bag（过滤/裁剪/归并） | `yomk::dds().bag().in_bags({...}).out_cfg(path).convert()`（结构化 `ConvertResult`） | `bag convert` | [bag-service.md](./bag-service.md) |
| Bag | 回放 bag | `yomk::dds().bag().dir(bagDir)[.rate/.topics/.loop/.offset/.delay/.wait_acked/.remaps/.read_ahead/.qos_file()].start_play()`（结构化 `PlayResult`；须先 `yomk::dds().bag()...create()`） | `bag play`（CLI 自动建删 bag 节点） | [bag-service.md](./bag-service.md) |
| Bag | 运行中控制（停止/暂停/继续/调速） | `yomk::dds().bag().stop_record()/pause_record()/resume_record()/stop_play()/pause_play()/resume_play()/set_play_rate(r)`（控制桥：无锁置位 `yomk::ctrl::dds` 标志，录制/回放阻塞期间仍可调用，远端可调） | 运行期 Ctrl+C 与键盘交互 | [bag-service.md](./bag-service.md) |

## 三、文档导航

| 文档 | 一句话职责 |
|---|---|
| [core-communication.md](./core-communication.md) | 节点生命周期、主题注册、发布订阅与回调消费、版本查询 |
| [loan-zero-copy.md](./loan-zero-copy.md) | plain 类型的借出（loan）零拷贝发布机制与池语义 |
| [qos-profiles.md](./qos-profiles.md) | DDSQosProfile 8 项配置、ROS2 预置底座、API/CLI 两侧 QoS 优先级 |
| [discovery-server.md](./discovery-server.md) | 发现服务器 UDP/TCP 直配、CLIENT 协议、跨域互通 |
| [xml-profiles.md](./xml-profiles.md) | yomk::dds().load_cfg() 语义与 participant 三级 profile 提取链 |
| [ros2-interop.md](./ros2-interop.md) | set_name 类型名直改实现与 ROS2 互通约束 |
| [debug-service.md](./debug-service.md) | 调试服务与 yomkdds 观察类命令的全能力说明 |
| [bag-service.md](./bag-service.md) | Bag 录制/元信息/重建/转换/回放全能力说明 |

> 横切主题：环境变量（域号、发现服务器开关、收敛次数等）统一记录在 [环境变量与公共配置参考](../manual/env-vars-reference.md)，功能文档不重复展开。
