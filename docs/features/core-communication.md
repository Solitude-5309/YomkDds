# 功能文档：核心通信（节点 / 主题 / 发布订阅 / 回调）

> **本文档覆盖范围**：YomkDdsHandler 核心通信服务的服务注册方式、dds() builder 链式 API 全形态、9 个功能端点的契约（请求包 / 回包 / 失败归因）、消息实例生命周期与并发纪律。Loan 借出细节见 [loan-zero-copy.md](./loan-zero-copy.md)，QoS 配置项语义见 [qos-profiles.md](./qos-profiles.md)，节点创建时叠加的发现直配见 [discovery-server.md](./discovery-server.md)、XML profiles 打底见 [xml-profiles.md](./xml-profiles.md)。

## 一、功能定位

核心通信是 YomkDds 的主体能力：在一个 YomkServerPy 进程内注册 `YomkDdsHandler` 服务（服务名 `/YomkDdsHandler`），经它创建命名 DDS 节点（每节点一个独立 `DomainParticipant`）、在节点上注册发布/订阅主题、发布消息与逐条回调消费。共 9 个端点，builder 链式 API 与统一请求两种形态等价（builder 终结内部走 `_facade.api_request` 统一请求链路）。

服务注册采用两形态之一（框架不做隐式发现）：

```python
from yomk.server import server
from yomk.dds import YomkDdsHandler, dds

server().async_thread(1).init()
# 形态一：类 + create()（README 推荐形态）
server().srv(YomkDdsHandler).create()
# 形态二：实例 + add()（examples/ 所有用例形态）
handler = YomkDdsHandler(server().instance())
server().srv_ptr(handler).add()
```

## 二、能力清单

| 能力 | builder 终结 | 端点 | 返回 |
|---|---|---|---|
| 版本查询 | `dds().version()` | `/get_version` | Response，`data` 为 `"YomkDds v<版本>"` 字符串 |
| XML profiles 加载 | `dds().load_cfg()` / `dds().xml(path).load_cfg()` | `/load_cfg` | Response（详见 [xml-profiles.md](./xml-profiles.md)） |
| 创建节点 | `dds().node(n)[.domain(d)][.udp_ds(loc)][.tcp_ds(loc)].create()` | `/create_node` | Response |
| 删除节点 | `dds().node(n).remove()` | `/delete_node` | Response |
| 注册发布主题 | `dds().node(n).topic(t)[.type(tp)][.qos(q)].create_pub()` | `/create_pub_topic` | Response |
| 注册订阅主题 | `dds().node(n).topic(t)[.type(tp)][.qos(q)].sub_cb(cb).create_sub()` | `/create_sub_topic` | Response |
| 发布消息 | `dds().node(n).topic(t)[.data(d)].publish()` | `/publish` | Response |
| 借出发布缓冲 | `dds().node(n).topic(t).loan()` | `/loan` | 借出样本（**唯一非 Response 终结**） |
| 归还借出缓冲 | `dds().node(n).topic(t)[.sample(s)].return_loan()` | `/return_loan` | Response |

统一请求形态（推荐优先使用框架封装好的统一请求接口，屏蔽 URL 之下的路由细节）：

```python
from yomk.msgs.dds import CreateNodeRequest
from yomk.url.dds import CREATE_NODE

resp = server().url(CREATE_NODE).msg(CreateNodeRequest(node_name="my_node", domain_id=0)).request()
```

端点常量与五章节内省描述常量集中定义在 `yomk.url.dds` 常量池（`GET_VERSION` / `LOAD_CFG` / `CREATE_NODE` / `DELETE_NODE` / `CREATE_PUB_TOPIC` / `CREATE_SUB_TOPIC` / `PUBLISH` / `LOAN` / `RETURN_LOAN` 及对应 `*_DESC`），请求载荷类定义在 `yomk.msgs.dds`。

## 三、使用方式概述

最小发布订阅闭环（完整可运行程序见 [quick-start.md](../manual/quick-start.md)）：

```python
import yomk.dds_idl.std_msgs as YomkDdsStd

# 1. 创建节点（未显式传入的项由请求构造期读环境变量缺省）
dds().node("my_node").create()

# 2. 注册发布主题（类型注册 + topic 建/复用 + writer 登记；注册后即可发布）
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()).create_pub()

# 3. 注册订阅主题（逐条回调；callback 必填，builder 侧未累积直接 Invalid 拦截）
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .sub_cb(lambda msg: print(msg.data())).create_sub()

# 4. 发布一条消息（data 借用语义：同步写入，caller 保留并自行管理其生命周期）
msg = YomkDdsStd.MString()
msg.data("hello")
dds().node("my_node").topic("chatter").data(msg).publish()
```

## 四、参数与约束

### 4.1 节点（create / remove）

- `node_name`：进程内唯一节点名，非空；节点名即 XML profiles 按名匹配的 profile 名（逐字全等）。
- `domain_id`：[0, 232]；显式传参直用，**None（未传入）由 `CreateNodeRequest` 构造期读 `YOMKDDS_DDS_DOMAIN_ID` 缺省**（未设置/非法/越界静默回落 0）。
- `udp_ds(loc)` / `tcp_ds(loc)`：发现服务器直配聚合串 `"ip[:port];ip[:port]"`（缺省端口 11811）；空串 = 不直配；None 由构造期经总开关 `YOMKDDS_USE_DISCOVER_SERVER` 门控读 `YOMKDDS_UDP/TCP_DISCOVER_SERVERS` 原值。语义详见 [discovery-server.md](./discovery-server.md)。
- `remove()`：teardown 释放参与者与全部关联实体并移除登记，**删除后节点名可复用**；与 `create()` 构销对，退出前应显式删除（确保 DDS 实体在 FastDDS 静态资源销毁前清理）。

### 4.2 主题（create_pub / create_sub）

- `type`：消息类型实例（`XxxPubSubType()`，caller 构造）。服务端持有引用，成败与否调用后 caller 不再依赖其生命周期（Python 引用语义，无所有权转移负担）。**未累积 type 不做 builder 侧拦截**，由节点层失败逐字回显。
- `qos`：`DDSQosProfile`；None 构造期回落全哨兵（保持 Fast DDS 底座），非哨兵项逐项覆盖。详见 [qos-profiles.md](./qos-profiles.md)。
- `sub_cb(cb)`：每收到一条消息回调一次；**callback 必填**（未累积直接 `Invalid`，不发请求）。回调在绑定内部接收线程执行，节点删除时随订阅一并清理。
- 同名同类型 topic 复用，同名异类型拒绝。

### 4.3 消息实例生命周期

- **发布（data）**：借用语义——`publish()` 同步写入，caller 保留引用并自行管理其生命周期；`write` 返回后可复用同一实例（examples 发布循环即复用单个 `MString`）。
- **订阅（callback）**：消息实例仅回调期间有效——复用接收缓冲，下一条到达即覆盖；需要留存时在回调内拷贝所需数据，不得持有实例跨回调使用。

### 4.4 并发纪律

- 服务层以 `_node_lock` 保护「查重-建点-登记」「查表-删除」临界区及 XML 缓存写入：**绑定工厂惰性初始化非线程安全，建点/删点必须串行**。
- 端点执行于服务请求池线程；订阅回调执行于绑定内部接收线程，回调内不得做长时间阻塞操作。

## 五、错误与边界行为

失败统一以 `ResStatus.Failed` 返回，`msg` 为逐字错误信息；三态口径见册入口页。逐字失败契约：

| 场景 | msg（逐字） |
|---|---|
| 节点名为空 | `node name is empty` |
| 域号越界 | `domainId [<d>] out of valid range [0,232]` |
| 节点重名 | `node [<name>] already exists` |
| 建点失败（含非法直配串） | `create node [<name>] failed: <逐因原因>` |
| 节点不存在（删除/注册/发布/借出/归还均同型） | `node [<name>] not exists` |
| 发布主题注册失败 | `createPubTopic [<t>] failed on node [<n>]`（含未累积 type/主题重名/同名异类型/QoS 非法组合） |
| 订阅主题注册失败 | `createSubTopic [<t>] failed on node [<n>]`（另含未累积 callback——builder 侧已 Invalid 拦截） |
| 发布失败 | `publish [<t>] failed on node [<n>]`（含主题未注册/数据空） |
| 订阅回调缺失（builder 侧） | `sub_cb() callback is required`（Invalid） |

边界行为：

- `get_version` 纯查询不碰 DDS，忽略载荷（None / 任意包均成功）；`import fastdds` 延迟到函数内，纯查询路径零开销。
- 建点失败显式 `teardown` 回收资源（节点层失败不内部回滚）；`delete_node` teardown 失败保留登记可重试。
- 未直配时经组播自动发现（同域可达）；跨域互通须走发现服务器直配（见 [discovery-server.md](./discovery-server.md)）。

## 六、与其他功能的关系

- **Loan**：借出/归还是本服务的两个端点，机制与绑定差异告知独立成篇，见 [loan-zero-copy.md](./loan-zero-copy.md)。
- **QoS**：`qos()` 累积器承载的 `DDSQosProfile` 语义见 [qos-profiles.md](./qos-profiles.md)。
- **发现服务器**：`udp_ds()/tcp_ds()` 直配串与启动脚本见 [discovery-server.md](./discovery-server.md)。
- **XML profiles**：`load_cfg()` 缓存与建点三级提取链见 [xml-profiles.md](./xml-profiles.md)。
- **ROS2 互通**：在主题注册的类型对象上 `set_name` 直改类型名即可互通，见 [ros2-interop.md](./ros2-interop.md)。

## 七、教程链接

- 从零跑通第一个发布订阅：[quick-start.md](../manual/quick-start.md)
- 回调消费、多节点多主题与资源清理：[pub-sub-tutorial.md](../manual/pub-sub-tutorial.md)

返回[功能文档入口](./README.md)。
