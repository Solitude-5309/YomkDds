# 使用手册：QoS 配置教程

> **本文档覆盖范围**：在主题注册链上配置端点 QoS——ROS2 预置底座的选择、基于底座的逐项覆盖、发布/订阅两侧的 QoS 匹配验证。QoS 全部配置项语义见 [../features/qos-profiles.md](../features/qos-profiles.md)；ROS2 互通场景见 [ros2-interop-tutorial.md](./ros2-interop-tutorial.md)。

## 目标

完成本文档后，你将：

1. 用三档 ROS2 预置底座快速对齐互通场景；
2. 在默认底座上逐项覆盖可靠性/持久性/历史深度；
3. 理解订阅端 RELIABLE 收不到 BEST_EFFORT 话题的匹配约束并正确选型。

## 前提与准备

- 已按 [quick-start.md](./quick-start.md) 跑通发布订阅；
- `DDSQosProfile` 与 4 个枚举从 `yomk.msgs.dds` 导入：

```python
from yomk.msgs.dds import (DDSQosProfile, DDSHistoryKind, DDSReliability,
                           DDSDurability, DDSLiveliness)
```

## 分步操作

### 第 1 步：直接使用 ROS2 预置底座

```python
# 发布端底座：KEEP_LAST(10)+RELIABLE+VOLATILE+AUTOMATIC
dds().node("node0").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .qos(DDSQosProfile.ros2_default_publisher()).create_pub()

# 订阅端底座：KEEP_LAST(10)+BEST_EFFORT+VOLATILE+AUTOMATIC
dds().node("node0").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .qos(DDSQosProfile.ros2_default_subscriber()).sub_cb(cb).create_sub()

# 传感器数据底座（两端通用）：KEEP_LAST(5)+BEST_EFFORT+VOLATILE+AUTOMATIC
dds().node("node0").topic("imu").type(YomkDdsStd.MStringPubSubType()) \
     .qos(DDSQosProfile.ros2_sensor_data()).create_pub()
```

### 第 2 步：基于底座逐项覆盖

```python
# 改历史深度与可靠性（其余项保持底座）
qos = DDSQosProfile.ros2_default_publisher()
qos.depth = 50
qos.reliability = DDSReliability.BEST_EFFORT
dds().node("node0").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .qos(qos).create_pub()

# 从默认底座出发：全哨兵 = 保持 Fast DDS 底座，非哨兵项逐项覆盖
qos2 = DDSQosProfile()
qos2.history_kind = DDSHistoryKind.KEEP_LAST
qos2.depth = 100
qos2.durability = DDSDurability.TRANSIENT_LOCAL     # 晚加入者回放历史
dds().node("node0").topic("state").type(YomkDdsStd.MStringPubSubType()) \
     .qos(qos2).create_pub()
```

哨兵规则：`Unset`（枚举）与 `< 0`（数值）= 不覆盖保持底座；`qos=None` 等价于全哨兵。

### 第 3 步：验证 QoS 匹配（收流为准）

```bash
# 终端 1：发布端示例（未设 qos，全哨兵 = Fast DDS 默认底座 BEST_EFFORT/VOLATILE）
python3 examples/example_yomk_dds_pub.py

# 终端 2：订阅端示例（同全哨兵默认底座）——BEST_EFFORT×BEST_EFFORT 匹配，正常收流
python3 examples/example_yomk_dds_sub.py
```

两个随库示例均未显式设 QoS（验证的是默认底座互通）。要验证匹配矩阵的其他格，
按第 2 步给两端分别配置底座/覆盖后对跑（如发布端 `ros2_default_publisher()`
配订阅端 `ros2_default_subscriber()`）。

匹配矩阵（DDS 规则）：

| 订阅端 requested \ 发布端 offered | RELIABLE | BEST_EFFORT |
|---|---|---|
| RELIABLE | 收到 | **收不到** |
| BEST_EFFORT | 收到 | 收到 |

## 预期输出

- 第 1/2 步注册均返回 `Succeeded`（`msg == "ok"`）；
- 第 3 步对跑两端逐条 `[SEND]` / `[RECV]` 对齐；
- 若把订阅端底座换成 `ros2_default_publisher()`（RELIABLE requested）而发布端改 BEST_EFFORT，订阅端静默收不到（匹配失败的典型现象）。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| 订阅端收不到 | 先查匹配矩阵：RELIABLE 订阅端收不到 BEST_EFFORT 话题——订阅端换 `ros2_default_subscriber()` |
| `createPubTopic [...] failed on node [...]` | QoS 非法组合（如 `liveliness_lease_ns` 不大于底座 announcement period）——逐项排查非哨兵项 |
| QoS 改了不生效 | 翻译发生在注册时——注册后再改 profile 实例不影响已注册端点，须删节点重建或换主题 |
| 晚加入的订阅端没有历史 | 发布端 durability 为 VOLATILE——改 `TRANSIENT_LOCAL` 并配 `KEEP_LAST` 深度 |
| 订阅端 lifespan 设置无效 | lifespan 是 writer 侧策略，订阅端翻译时忽略——在发布端设置 |

## 延伸阅读

- 全部 8 项配置与哨兵语义：[../features/qos-profiles.md](../features/qos-profiles.md)
- ROS2 互通的底座选型与验收：[ros2-interop-tutorial.md](./ros2-interop-tutorial.md)

返回[手册入口](./README.md)。
