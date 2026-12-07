# 功能文档

本册回答一个问题：**YomkDds Python 扩展提供哪些功能，每个功能的能力边界与参数约束是什么**。

- 想知道「怎么一步步用」，请转到[用户使用手册册](../manual/README.md)
- 本册的阅读方式：从「功能全景」找到能力条目 → 进入对应小文档查「能力清单 / 参数与约束 / 错误与边界行为」

## 一、功能全景

YomkDds 是 [YomkServerPy](https://github.com/Solitude-5309/YomkServerPy) 框架的 DDS 分布式通信扩展（PEP 420 命名空间并入形态），集成 Fast DDS（`thirdparty/` 随库安装）提供分布式发布订阅能力。用户经 `yomk.dds` 的 builder 链式 API 操作核心通信服务，统一请求形态与 builder 终结内部均走框架 `_facade.api_request` 链路：

```mermaid
flowchart LR
    U["用户 Python 程序"]

    subgraph YomkDds["YomkDds API（经 YomkServerPy 服务注册）"]
        B["dds() builder 链<br>（version/load_cfg/xml/node/topic…）"]
        S["YomkDdsHandler<br>核心通信服务（/YomkDdsHandler，9 端点）"]
    end

    B --> S
    S --> D["Fast DDS<br>（DomainParticipant / DataWriter / DataReader）"]
    D --> N["DDS 域内其他参与者<br>（YomkDds / ROS2 / 任意 DDS 程序）"]
    D -.->|发现| DS["发现服务器<br>yomkdds_launch_discover_server.sh"]
```

服务与调用侧的职责划分：

| 组件 | 职责 | API 入口 |
|---|---|---|
| YomkDdsHandler | 节点生命周期、主题注册、发布订阅、Loan、XML profiles 缓存 | `server().srv(YomkDdsHandler).create()` 显式注册 |
| dds() builder | 模块自有接口的链式便捷封装（version / load_cfg / xml / node / topic 分面） | `dds()` 域入口（禁止缓存复用） |
| yomkdds_build_idl | IDL 类型一键 生成/编译/安装（`yomk/dds_idl/` 类型域） | `<前缀>/bin/yomkdds_build_idl` |
| yomkdds_launch_discover_server | 启动 Fast DDS 发现服务器（UDP/TCP，前台运行） | `bash scripts/yomkdds_launch_discover_server.sh` |

> 命名说明：实现类为 `YomkDdsHandler`（`YomkService` 子类，服务名 `/YomkDdsHandler`）；框架只拉起 5 个内置服务、**不做隐式发现**，扩展服务须由使用方显式注册后端点才可达。

> 除链式 `loan()`（返回值即借出样本指针，判空即失败判定）外，builder 终结均返回 `Response`，调用后须判 `status == ResStatus.Succeeded`；失败时可读 `msg` 获取逐字错误信息。三态口径：成功 `Succeeded`、存在性未命中/执行失败 `Failed`、入参非法（builder 侧拦截）`Invalid`。

## 二、功能速查矩阵

| 功能域 | 能力 | builder 链式 API | 统一请求端点 | 详见 |
|---|---|---|---|---|
| 核心通信 | 版本查询 | `dds().version()` | `GET_VERSION` | [core-communication.md](./core-communication.md) |
| 核心通信 | 创建节点（域号 + UDP/TCP 直配，env 缺省） | `dds().node(name).domain(d).udp_ds(loc).tcp_ds(loc).create()` | `CREATE_NODE` | [core-communication.md](./core-communication.md) |
| 核心通信 | 删除节点（teardown，名称可复用） | `dds().node(name).remove()` | `DELETE_NODE` | [core-communication.md](./core-communication.md) |
| 核心通信 | 注册发布/订阅主题（QoS 累积） | `dds().node(...).topic(...).type(...).qos(q).create_pub()` / `...sub_cb(cb).create_sub()` | `CREATE_PUB_TOPIC` / `CREATE_SUB_TOPIC` | [core-communication.md](./core-communication.md) |
| 核心通信 | 发布消息（借用语义） | `dds().node(...).topic(...).data(d).publish()` | `PUBLISH` | [core-communication.md](./core-communication.md) |
| 核心通信 | XML profiles 加载（缺省路径读 env） | `dds().load_cfg()` / `dds().xml(path).load_cfg()` | `LOAD_CFG` | [xml-profiles.md](./xml-profiles.md) |
| Loan | 借出发布缓冲（唯一非 Response 终结） | `dds().node(...).topic(...).loan()` | `LOAN` | [loan-zero-copy.md](./loan-zero-copy.md) |
| Loan | 归还未发布的借出缓冲 | `dds().node(...).topic(...)[.sample(s)].return_loan()` | `RETURN_LOAN` | [loan-zero-copy.md](./loan-zero-copy.md) |
| QoS | 端点 QoS 描述（8 项哨兵 + ROS2 三档底座） | `DDSQosProfile`（qos() 累积器） | `CREATE_PUB/SUB_TOPIC` 载荷 | [qos-profiles.md](./qos-profiles.md) |
| 发现 | 发现服务器 UDP/TCP 直配 | `dds().node(...).udp_ds(loc).tcp_ds(loc)` 直配累积器 | `CREATE_NODE` 载荷 | [discovery-server.md](./discovery-server.md) |
| 发现 | 直配串环境变量缺省（总开关门控） | `node(...).create()` 缺省形态 | `CreateNodeRequest` 构造期 | [discovery-server.md](./discovery-server.md) |
| 发现 | 启动发现服务器进程 | `yomkdds_launch_discover_server.sh`（--ip/--port/--type） | — | [discovery-server.md](./discovery-server.md) |
| XML | XML profiles 三级提取链（建点打底） | 建点时自动消费 load_cfg 缓存 | 建点链路内部 | [xml-profiles.md](./xml-profiles.md) |
| XML | XML 路径环境变量缺省（总开关门控） | `dds().load_cfg()` 缺省形态 | `LoadCfgRequest` 构造期 | [xml-profiles.md](./xml-profiles.md) |
| 互通 | 与 ROS2 收发同类型消息 | 类型对象注册前 `set_name("std_msgs::msg::dds_::String_")`（编程约定） | — | [ros2-interop.md](./ros2-interop.md) |

## 三、文档导航

| 文档 | 一句话职责 |
|---|---|
| [core-communication.md](./core-communication.md) | 服务注册、节点生命周期、主题注册、发布订阅与回调消费、版本查询 |
| [loan-zero-copy.md](./loan-zero-copy.md) | Loan 借出零拷贝发布机制、绑定差异告知（恒失败回退）与样本生命周期 |
| [qos-profiles.md](./qos-profiles.md) | DDSQosProfile 8 项配置、哨兵缺省语义、ROS2 三档预置底座 |
| [discovery-server.md](./discovery-server.md) | 发现服务器 UDP/TCP 直配、聚合串格式、环境变量缺省、启动脚本与跨域互通 |
| [xml-profiles.md](./xml-profiles.md) | load_cfg 端点语义与 participant 三级 profile 提取链 |
| [ros2-interop.md](./ros2-interop.md) | set_name 类型名直改、rt/ 话题前缀与 ROS2 互通约束 |

> 横切主题：环境变量（域号、发现服务器开关与直配串、XML 总开关与路径）统一记录在 [环境变量与公共配置参考](../manual/env-vars-reference.md)，功能文档不重复展开。
