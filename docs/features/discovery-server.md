# 功能文档：发现服务器（UDP/TCP 直配）

> **本文档覆盖范围**：发现服务器直配的机制语义（CLIENT 协议、跨域互通）、直配聚合串格式与逐字校验、环境变量缺省（总开关门控）、TCP 直配差异告知、`yomkdds_launch_discover_server.sh` 启动脚本与 XML discoveryServersList 的叠加优先级。操作步骤见手册 [discovery-server-tutorial.md](../manual/discovery-server-tutorial.md)；环境变量速查见 [env-vars-reference.md](../manual/env-vars-reference.md)。

## 一、功能定位

DDS 默认经组播自动发现（仅同域同网段可达）。多播受限/跨网段/跨域环境改用**发现服务器（Discovery Server）**模式：节点以 CLIENT 角色把发现流量单播直送 server。YomkDds 在节点创建链上以 `udp_ds(loc)` / `tcp_ds(loc)` 两个直配累积器承载，server 进程由随库脚本 `yomkdds_launch_discover_server.sh` 启动。

```mermaid
flowchart LR
    P1["node pub（域 100）<br>CLIENT"] -->|单播发现| S["Discovery Server<br>（server id -i 0）"]
    P2["node sub（域 200）<br>CLIENT"] -->|单播发现| S
    P1 <-.->|收发| P2
    S --- SC["yomkdds_launch_discover_server.sh<br>--type udp|tcp --ip --port"]
```

## 二、能力清单

| 能力 | 入口 | 说明 |
|---|---|---|
| UDP 直配 | `dds().node(n).udp_ds(loc).create()` | 完整可用（发现与收发） |
| TCP 直配 | `dds().node(n).tcp_ds(loc).create()` | 差异告知见下文 |
| UDP/TCP 混用 | 链上同时累积两路 | 两路 server 列表合并推送 |
| 环境变量缺省 | `dds().node(n).create()`（全缺省形态） | 总开关门控读 env，见 4.2 节 |
| 启动 server | `bash scripts/yomkdds_launch_discover_server.sh` | 前台运行，Ctrl+C 停止 |

## 三、使用方式概述

```python
# 显式直配（单 server，缺省端口 11811）
dds().node("my_node").domain(0).udp_ds("192.168.10.5:11811").create()

# 多 server（分号分隔）
dds().node("my_node").domain(0) \
     .udp_ds("192.168.10.5;192.168.10.6:11812") \
     .tcp_ds("192.168.20.5:12100").create()

# env 自动直配：总开关开时未传入的直配项读 env 原值
dds().node("my_node").create()
```

## 四、参数与约束

### 4.1 直配聚合串

- 格式：`"ip[:port];ip[:port]"`，port 缺省 11811（同 `ROS_DISCOVERY_SERVER` 官方缺省），显式项 1..65535。
- **空串 = 不直配**；非法串在建点时失败并**逐字回显原因**（非法直配串必须在建参与者之前失败）。
- 四类逐字错误串（源码 `FastDDSXmlHelper.parse_server_locator`）：`empty server item in serverLocator [<spec>]`、`empty address in serverLocator item [<item>]`、`invalid port in serverLocator item [<item>]`、`port out of range [1,65535] in serverLocator item [<item>]`。
- IP 解析用 `inet_pton`（严格 a.b.c.d 完整形式，`"127.1"` 类简写不认）；非法 ip 建点成功但该 locator 永不连通。

### 4.2 环境变量缺省（None 构造期求值，逐次构造）

| 环境变量 | 语义 |
|---|---|
| `YOMKDDS_USE_DISCOVER_SERVER` | 总开关；仅 `"true"` 或 `"1"`（大小写不敏感）为开 |
| `YOMKDDS_UDP_DISCOVER_SERVERS` | UDP 通道聚合串原值 |
| `YOMKDDS_TCP_DISCOVER_SERVERS` | TCP 通道聚合串原值 |

- 总开关关闭时 env 已设置也忽略（取空串 = 不直配）；开启时取 env 原值，未设置 → 空串。
- 显式传入 `udp_ds()/tcp_ds()` 直用不读 env；均不传才走缺省。

### 4.3 TCP 直配差异告知（源码 FastDDSXmlHelper / FastDDSNode 文件头同源）

绑定（Fast-DDS-python 2.6.1）未导出传输描述符类，无法为 TCP 项追加 TCPv4 传输（内置默认传输集 UDPv4 + SHM 不含 TCPv4）。本层**照推 TCPv4 locator：建点成功，但实际连通需 XML profiles 提供 TCPv4 传输**（XSD 支持 `transport_descriptor type="TCPv4"`、绑定已有 `load_XML_profiles_file`，均已实测）或绑定升级。**UDP 直配不受影响，完整可用**。

### 4.4 叠加优先级与 CLIENT 语义

- 合并语义：**直配覆盖 XML discoveryServersList 打底（直配 > XML > 默认）**；任一直配串非法整体失败且不改 QoS（parse 全通过后才触碰 qos）。
- CLIENT 模式禁用多播 PDP，发现流量单播直送 server；**DS 模式下 server 不校验域号**（跨域互通的机制基础，examples/example_discover_server_pub.py 域 100 与 sub 域 200 互通）。
- server 侧：`fast-discovery-server` 工具由 `yomkdds_launch_discover_server.sh` 按序探测安装树产物定位；server id 固定 `-i 0`；端口缺省随 `--type`（udp → 11811，tcp → 42100）。

## 五、错误与边界行为

- 直配串非法 → 建点失败：`create node [<name>] failed: <四类逐字错误串之一>`（建参与者之前失败，不产生半建节点）。
- 总开关未开 + 未显式直配 → 回落多播发现：跨域场景静默不互通（非法串显式报错而非静默退化成多播发现，是代码行为；总开关未开则完全走多播，无提示）。
- TCP 直配建点成功但连通不上时，排查方向是 XML TCPv4 传输是否已装载（见 [xml-profiles.md](./xml-profiles.md)）。

## 六、与其他功能的关系

- **XML profiles**：XML 可提供 discoveryServersList 打底与 TCPv4 传输描述符，直配覆盖 XML 的 server 列表，主责方为 [xml-profiles.md](./xml-profiles.md)。
- **节点创建契约**：`udp_ds()/tcp_ds()` 是节点创建链的累积器，见 [core-communication.md](./core-communication.md)。

## 七、教程链接

- 三终端跨域互通实操（server + pub + sub）：[discovery-server-tutorial.md](../manual/discovery-server-tutorial.md)

返回[功能文档入口](./README.md)。
