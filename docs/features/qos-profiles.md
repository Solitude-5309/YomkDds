# 功能文档：QoS 配置（DDSQosProfile）

> **本文档覆盖范围**：`DDSQosProfile` 的 8 项配置与哨兵缺省语义、4 个枚举类型、ROS2 三档预置底座、writer/reader 两侧的翻译规则与非法组合边界。QoS 经主题注册的 `qos()` 累积器传入，主题注册契约见 [core-communication.md](./core-communication.md)；ROS2 互通场景的底座选择见 [ros2-interop.md](./ros2-interop.md)。

## 一、功能定位

`DDSQosProfile`（定义于 `yomk.msgs.dds`）是端点 QoS 的描述类：以 8 项可配置字段描述 DataWriter/DataReader 的传输语义，翻译在节点层完成（`_to_writer_qos` / `_to_reader_qos`，枚举到 policy 显式映射，与绑定内部枚举解耦，不做数值直译）。

## 二、能力清单

### 2.1 八项配置与哨兵缺省

| 字段 | 类型 | 哨兵（不覆盖） | 含义 |
|---|---|---|---|
| `history_kind` | `DDSHistoryKind` | `Unset` | 历史策略：`KEEP_LAST` / `KEEP_ALL` |
| `depth` | int | `< 0` | KEEP_LAST 历史深度（KEEP_ALL 时忽略） |
| `reliability` | `DDSReliability` | `Unset` | 可靠性：`RELIABLE` / `BEST_EFFORT` |
| `durability` | `DDSDurability` | `Unset` | 持久性：`TRANSIENT_LOCAL` / `VOLATILE` |
| `liveliness` | `DDSLiveliness` | `Unset` | 存活确认：`AUTOMATIC` / `MANUAL_BY_TOPIC` |
| `deadline_ns` | int | `< 0` | deadline period（纳秒） |
| `lifespan_ns` | int | `< 0` | 消息寿命（纳秒，writer 侧策略） |
| `liveliness_lease_ns` | int | `< 0` | liveliness lease（纳秒） |

哨兵语义：**全哨兵缺省 = 保持 Fast DDS 底座**（`qos=None` 构造期回落全哨兵实例）；非哨兵项逐项覆盖。

### 2.2 ROS2 预置底座（三档类方法）

| 底座 | 配置 | 适用 |
|---|---|---|
| `DDSQosProfile.ros2_default_publisher()` | KEEP_LAST(10) + RELIABLE + VOLATILE + AUTOMATIC（时间三项保持 -1，底座 ∞ 等值 ROS2 默认） | ROS2 互通发布端（offered 匹配任意 ROS2 请求） |
| `DDSQosProfile.ros2_default_subscriber()` | KEEP_LAST(10) + BEST_EFFORT + VOLATILE + AUTOMATIC | ROS2 互通订阅端（requested 匹配任意 offer） |
| `DDSQosProfile.ros2_sensor_data()` | KEEP_LAST(5) + BEST_EFFORT + VOLATILE + AUTOMATIC | ROS2 传感器数据底座（两端通用） |

> 注意：RELIABLE 版订阅端**收不到** BEST_EFFORT 话题（`ros2_default_subscriber` 源码注释同款告知）。

## 三、使用方式概述

```python
from yomk.msgs.dds import DDSQosProfile, DDSReliability, DDSDurability

# ROS2 底座直接使用
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .qos(DDSQosProfile.ros2_default_publisher()).create_pub()

# 逐项覆盖：基于底座改可靠性，或在默认底座上单项覆盖
qos = DDSQosProfile.ros2_default_publisher()
qos.reliability = DDSReliability.BEST_EFFORT
qos.durability = DDSDurability.VOLATILE
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()).qos(qos).create_sub()
```

## 四、参数与约束

- 翻译时机：`create_pub_topic` / `create_sub_topic` 注册时翻译为 writer/reader QoS，此后修改 profile 实例不影响已注册端点。
- **reader 侧无 lifespan**（writer 侧策略）：订阅端翻译时忽略 `lifespan_ns`。
- `liveliness_lease_ns` 须大于底座 announcement period 才合法（非法组合注册失败）。
- QoS 非法组合在注册端点时失败（`createPubTopic/createSubTopic ... failed on node [...]`），保持底座不生效。
- 直配串与 XML profiles 是 participant 级配置（节点层），`DDSQosProfile` 是端点级配置（主题层），二者叠加不冲突——participant 打底见 [xml-profiles.md](./xml-profiles.md) 与 [discovery-server.md](./discovery-server.md)。

## 五、错误与边界行为

- 未累积 type 或 QoS 非法组合 → 注册失败逐字回显（见 [core-communication.md](./core-communication.md) 失败契约表）。
- ROS2 匹配矩阵约束：发布端 offered 与订阅端 requested 的匹配遵循 DDS 规则——BEST_EFFORT 端点可被任意对端匹配，RELIABLE 端点只与 RELIABLE 对端匹配（订阅端 RELIABLE 版收不到 BEST_EFFORT 话题）。

## 六、与其他功能的关系

- ROS2 互通的底座选择与 rt/ 话题前缀：[ros2-interop.md](./ros2-interop.md)
- 主题注册契约：[core-communication.md](./core-communication.md)

## 七、教程链接

- QoS 配置实操（底座选择、逐项覆盖、互通匹配验证）：[qos-tutorial.md](../manual/qos-tutorial.md)

返回[功能文档入口](./README.md)。
