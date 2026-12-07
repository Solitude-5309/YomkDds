# 使用手册：快速开始（第一个发布订阅）

> **本文档覆盖范围**：用一个最小闭环程序跑通 YomkDds 发布订阅——同进程内发布并收到消息（完整代码逐段讲解），以及用两个安装好的示例程序观察跨进程发布/订阅（双进程 hello world）。回调消费细节、消息实例生命周期与多节点多主题见 [pub-sub-tutorial.md](./pub-sub-tutorial.md)。

## 目标

完成本文档后，你将：

1. 运行第一个 YomkDds 发布订阅程序（同进程内发布 5 条 MString 消息并在订阅回调中收到，`examples/example_yomk_dds_topic.py`）；
2. 用两个终端分别运行 `examples/example_yomk_dds_pub.py` / `examples/example_yomk_dds_sub.py`，观察跨进程发布/订阅；
3. 掌握三条关键注意事项：发现时序（发布前等待）、消息实例回调期有效性、退出前显式删节点。

## 前提与准备

- 已按 [setup-and-build.md](./setup-and-build.md) 完成 YomkDds 编译安装（`import fastdds`、`from yomk.dds import dds`、`from yomk.dds_idl.std_msgs import MString` 三条导入冒烟通过）；
- 示例统一从 `$YOMK_PREFIX_PATH`（缺省 `/opt/yomk`）安装树导入，运行前确认 `YOMK_PREFIX_PATH` 已由框架安装环节配置；
- 域号缺省取环境变量 `YOMKDDS_DDS_DOMAIN_ID`（无/非法回落 0；仅同域节点互通）。

## 分步操作

### 第 1 步：同进程闭环示例（发布 + 订阅 + 收到）

直接运行安装树随库示例：

```bash
python3 examples/example_yomk_dds_topic.py
```

该程序覆盖 `create_node / create_pub_topic / create_sub_topic / publish / delete_node` 全流程（完整源码见 `examples/example_yomk_dds_topic.py`）。核心骨架逐段：

```python
import os, sys, time
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")          # 安装树导入引导
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server                        # noqa: E402
from yomk.msgs.server import ResStatus                # noqa: E402
from yomk.dds import YomkDdsHandler, dds              # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd            # noqa: E402

server().async_thread(1).init()
handler = YomkDdsHandler(server().instance())
server().srv_ptr(handler).add()                       # 显式注册（框架不做隐式发现）

# 查看版本（链式 version() 返回 Response，data 位为版本字符串）
vresp = dds().version()
if vresp.status == ResStatus.Succeeded:
    print(vresp.data)                                 # "YomkDds v<版本>"

# 1. 创建节点（每节点一个独立 DDS 参与者）
dds().node("node0").create()

# 2. 注册发布主题
dds().node("node0").topic("dds_demo_topic").type(
    YomkDdsStd.MStringPubSubType()).create_pub()

# 3. 注册订阅主题（回调累加计数；消息实例仅回调期间有效）
received = []

def on_message(msg):
    received.append(msg.data())
    print(f"[RECV] 收到消息: {msg.data()}")

dds().node("node0").topic("dds_demo_topic").type(
    YomkDdsStd.MStringPubSubType()).sub_cb(on_message).create_sub()

# 4. 等待 DDS discovery 完成后发布 5 条消息（复用同一消息实例）
time.sleep(1.0)
msg = YomkDdsStd.MString()
for i in range(5):
    msg.data(f"Hello YomkDdsHandler {i}")
    resp = dds().node("node0").topic("dds_demo_topic").data(msg).publish()
    time.sleep(0.1)

# 5. 等待接收完成（首条消息可能因发现时序丢失），打印接收统计
time.sleep(1.0)
print(f"[RESULT] 接收={len(received)}/5")

# 6. 退出前销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
dds().node("node0").remove()
```

要点：

- 每个 builder 终结返回 `Response`，生产代码须判 `resp.status != ResStatus.Succeeded` 并读 `resp.msg`（示例中省略判错仅为你阅读简洁）；
- 发布循环**复用同一个消息实例**（`data` 借用语义：同步写入，caller 保留并自行管理其生命周期）；
- 发布前 `time.sleep(1.0)` 等发现匹配，发布后同样等待投递。

### 第 2 步：双进程演示（跨进程发布/订阅）

```bash
# 终端 1（订阅端，先启后停均可）
python3 examples/example_yomk_dds_sub.py

# 终端 2（发布端，1Hz 持续发布直至 Ctrl+C）
python3 examples/example_yomk_dds_pub.py
```

两进程同域即可互通（顺序任意）；发布端 Ctrl+C 停止发布并清理退出，订阅端 Ctrl+C 退出并打印总收条数。

## 预期输出

### 同进程示例

```
[ExampleYomkDdsTopic] === YomkDdsHandler::getVersion ===
[YomkDdsHandler] YomkDds v0.2.21
[ExampleYomkDdsTopic] === YomkDdsHandler::createNode ===
[ExampleYomkDdsTopic] === YomkDdsHandler::createPubTopic ===
[ExampleYomkDdsTopic] === YomkDdsHandler::createSubTopic ===
[ExampleYomkDdsTopic] === YomkDdsHandler::publish ===
[ExampleYomkDdsTopic] [SEND] 发布消息: Hello YomkDdsHandler 0
[ExampleYomkDdsTopic] [RECV] 收到消息: Hello YomkDdsHandler 0
...
[ExampleYomkDdsTopic] [RESULT] 接收=5/5 最后一条=Hello YomkDdsHandler 4
[ExampleYomkDdsTopic] === YomkDdsHandler::deleteNode ===
```

### 双进程演示

```
# 终端 1
[ExampleYomkDdsSub] subscribing hello_world, press Ctrl+C to exit
[ExampleYomkDdsSub] [RECV] hello world 0
[ExampleYomkDdsSub] [RECV] hello world 1
...
# Ctrl+C 退出：[ExampleYomkDdsSub] received total=N messages
# 终端 2
[ExampleYomkDdsPub] [SEND] hello world 0
[ExampleYomkDdsPub] [SEND] hello world 1
...
# Ctrl+C 退出：[ExampleYomkDdsPub] publish done: total=N failed=M
```

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| `create node failed: node [node0] already exists` | 节点名进程内唯一——换名或先 `remove()` |
| 首条消息丢失 | 发现时序——发布前保留 `time.sleep(1.0)` 等匹配（同进程示例统计即体现） |
| 两进程不互通 | 域号不同（`YOMKDDS_DDS_DOMAIN_ID` 只在其中一端生效）；确认两端 env 一致 |
| import 失败 | 安装树导入引导依赖 `YOMK_PREFIX_PATH`，确认 [setup-and-build.md](./setup-and-build.md) 第 2 步通过 |
| `sub_cb() callback is required` | 订阅注册链漏了 `.sub_cb(cb)`（callback 必填） |
| 跨进程同机两个进程节点重名 | 节点名唯一性为**进程内**登记，不同进程可同名；同进程内才冲突 |

## 延伸阅读

- 回调消费、消息实例生命周期、多节点多主题与资源清理：[pub-sub-tutorial.md](./pub-sub-tutorial.md)
- 零拷贝发布与判空回退：[loan-tutorial.md](./loan-tutorial.md)
- 接口契约细节：[../features/core-communication.md](../features/core-communication.md)

返回[手册入口](./README.md)。
