# 使用手册：发布订阅进阶教程

> **本文档覆盖范围**：订阅回调的正确消费方式、消息类型的定义与导入、多节点跨进程收发、多主题注册规则与资源清理。第一个程序见 [quick-start.md](./quick-start.md)；接口契约细节见 [../features/core-communication.md](../features/core-communication.md)。

## 目标

完成本文档后，你将：

1. 正确编写订阅回调（回调期有效性约束、留存数据的拷贝姿势）；
2. 定义并安装自己的消息类型（IDL → 安装 → import）；
3. 组织多节点跨进程收发与多主题注册；
4. 掌握进程退出前的资源清理不变式。

## 前提与准备

- 已按 [quick-start.md](./quick-start.md) 跑通同进程闭环示例；
- 理解 builder 链形态：`dds().node(n).topic(t).type(tp).sub_cb(cb).create_sub()`（累积环节返回 builder 自身，终结无参执行）。

## 分步操作

### 第 1 步：订阅回调的正确消费

回调由框架在绑定内部接收线程中逐条调用：

```python
received = []
last_msg = [""]

def on_message(msg):
    # msg 是消息实例，仅回调期间有效——复用接收缓冲，下一条到达即覆盖
    last_msg[0] = msg.data()       # 字段读取走 getter
    received.append(msg.data())    # 需要留存时在回调内拷贝所需数据
    print(f"[RECV] {msg.data()}")
```

约束：

- **不得持有消息实例跨回调使用**（下一条到达即覆盖接收缓冲）；
- 回调在接收线程执行，**不得做长时间阻塞操作**（会拖慢收流）；
- 注册时 callback 必填，漏传直接 `Invalid`（`sub_cb() callback is required`），不发请求。

### 第 2 步：定义并安装自己的消息类型

1. 编写 `.idl` 放入 `idl/` 目录（字段与结构参考 `idl/std_msgs.idl`）：

```idl
module yomk { module dds_idl { module demo {
struct MPosition {
    double x;
    double y;
};
}; }; };
```

2. 一键安装（详见 [idl-type-install.md](./idl-type-install.md)）：

```bash
bash scripts/yomkdds_build_idl.sh idl/demo.idl -p /opt/yomk
```

3. 导入与收发（字段走 getter/setter）：

```python
from yomk.dds_idl.demo import MPosition, MPositionPubSubType

dds().node("node0").topic("position").type(MPositionPubSubType()).create_pub()
p = MPosition()
p.x(1.0)
p.y(2.0)
dds().node("node0").topic("position").data(p).publish()
```

### 第 3 步：多节点跨进程收发

节点名唯一性是**进程内**登记（不同进程可同名），互通只要求同域：

```python
# 进程 A
dds().node("nodeA").domain(0).create()
dds().node("nodeA").topic("t1").type(YomkDdsStd.MStringPubSubType()).create_pub()

# 进程 B（同域 0 即通）
dds().node("nodeB").domain(0).create()
dds().node("nodeB").topic("t1").type(YomkDdsStd.MStringPubSubType()) \
     .sub_cb(lambda m: print(m.data())).create_sub()
```

- 未显式传 `domain()` 时由 `CreateNodeRequest` 构造期读 `YOMKDDS_DDS_DOMAIN_ID` 缺省（未设置回落 0）；
- 跨网段/跨域场景走发现服务器直配（见 [discovery-server-tutorial.md](./discovery-server-tutorial.md)）。

### 第 4 步：多主题注册

```python
# 同一节点注册多个主题（各自独立类型与 QoS）
dds().node("node0").topic("text").type(YomkDdsStd.MStringPubSubType()).create_pub()
dds().node("node0").topic("count").type(YomkDdsStd.MInt32PubSubType()).create_pub()
```

规则：

- 同名**同类型** topic 复用；同名**异类型**拒绝；
- 主题注册后即可发布/接收；订阅与发布可注册在同一节点（自发自收）。

### 第 5 步：资源清理

```python
# 退出前显式销毁节点：teardown 释放参与者与全部关联实体，删除后节点名可复用
dds().node("node0").remove()
```

- 清理不变式：**退出前删除所有创建过的节点**，确保 DDS 实体在 FastDDS 静态资源销毁前清理（examples 全部遵循）；
- 订阅回调生命周期由节点管理，节点删除时随订阅一并清理；
- 建点失败不内部回滚——服务层失败响应已显式回收资源，业务侧无需补救。

## 预期输出

多节点对跑时，进程 B 逐条打印订阅内容；进程 A 逐条打印发送内容。同进程自发自收统计形态见 [quick-start.md](./quick-start.md) 的「预期输出」。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| 后台/CI 运行示例卡在注册 | 框架 init 交互线程继承 tty 时会阻塞请求——后台运行以 `</dev/null` 重定向 stdin |
| 回调里读到的值总被覆盖 | 持有实例跨回调使用——改为回调内拷贝所需数据 |
| `createSubTopic [...] failed on node [...]` | 检查是否漏 `.type(tp)`、callback 是否注册、主题同名异类型 |
| 发布报主题未注册 | `publish` 前该主题须先经 `create_pub_topic` 注册 |
| 收不到跨进程消息 | 两端域号不一致；或对端未注册（先启订阅端再发更稳） |
| `domainId [...] out of valid range [0,232]` | 显式传入的域号越界；env `YOMKDDS_DDS_DOMAIN_ID` 越界则静默回落 0 |

## 延伸阅读

- 零拷贝发布与判空回退：[loan-tutorial.md](./loan-tutorial.md)
- QoS 配置：[qos-tutorial.md](./qos-tutorial.md)
- 环境变量缺省行为：[env-vars-reference.md](./env-vars-reference.md)

返回[手册入口](./README.md)。
