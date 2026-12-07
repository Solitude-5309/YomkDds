# 使用手册：ROS2 互通教程

> **本文档覆盖范围**：与 ROS2（Humble 等）双向收发的实操——发布方向（YomkDds 发、ros2 收）与订阅方向（ros2 发、YomkDds 收），互通三前提的落地代码、真机回归脚本 `test/run_ros2_interop.sh` 与常见假失败排障。机制契约见 [../features/ros2-interop.md](../features/ros2-interop.md)；底座 QoS 语义见 [qos-tutorial.md](./qos-tutorial.md)。

## 目标

完成本文档后，你将：

1. 用随库示例与 `ros2 topic echo` / `ros2 topic pub` 双向互通验收；
2. 在自己的代码里落地互通三前提（类型名 / 话题名 / QoS）；
3. 会跑真机回归脚本并规避发现时序假失败。

## 前提与准备

- YomkDds 已安装（[setup-and-build.md](./setup-and-build.md)）；
- ROS2 环境可用（`source /opt/ros/<distro>/setup.bash`，本教程以 Humble 为例）；
- 互通三前提（缺一不可）：类型对象 `set_name` 成 ROS2 约定名、话题名带 `rt/` 前缀、QoS 用 ROS2 底座；域 0 对齐 ROS2 默认域。

## 分步操作

### 第 1 步：发布方向——YomkDds 发、ros2 收

```bash
# 终端 1：随库互通发布端（1Hz 持续发布）
python3 examples/example_ros2_interop_pub.py

# 终端 2：ROS2 侧验收
ros2 topic echo /chatter_interop std_msgs/msg/String
```

发布端代码要点（完整源码 `examples/example_ros2_interop_pub.py`）：

```python
dds().node("interop_pub").domain(0).create()            # 域 0 对齐 ROS2

pub_type = YomkDdsStd.MStringPubSubType()
pub_type.set_name("std_msgs::msg::dds_::String_")       # 注册前直改类型名
dds().node("interop_pub").topic("rt/chatter_interop").type(pub_type) \
     .qos(DDSQosProfile.ros2_default_publisher()).create_pub()
# 话题名直接写 rt/ 全名（rmw_fastrtps 对 ROS2 语义话题名自动加 rt/ 前缀）
```

### 第 2 步：订阅方向——ros2 发、YomkDds 收

```bash
# 终端 1：随库互通订阅端（逐条打印 [RECV]）
python3 examples/example_ros2_interop_sub.py

# 终端 2：ROS2 侧发布（VOLATILE 不回放，先启订阅端再发）
ros2 topic pub /chatter_interop std_msgs/msg/String "data: hello" -r 1
```

订阅端代码要点：同款 `set_name` + `topic("rt/chatter_interop")` + `DDSQosProfile.ros2_default_subscriber()` 底座 + `sub_cb(cb).create_sub()`（完整源码 `examples/example_ros2_interop_sub.py`）。

### 第 3 步：真机回归脚本（可选）

```bash
./test/run_ros2_interop.sh
```

脚本自动探测 ROS 版本（优先继承当前终端已 source 的 `ROS_DISTRO`，否则取 `/opt/ros/*` 字典序最后一个），执行两项判定：

- **方向 1**：`test_ros2_interop_pub.py`（set_name 新名 + 1Hz 发 30 条）→ `ros2 topic echo`（6s 窗口）收到多条；
- **方向 2**：`ros2 topic pub` 三路各 1Hz 发 3 条 → `test_ros2_interop_sub.py` 收满 3 条即退。

退出码 0 = 两项全过。

## 预期输出

- 第 1 步：`ros2 topic echo` 逐条打印 `data: interop hello N`（随库示例的消息内容）；
- 第 2 步：订阅端逐条打印 `[RECV] hello`；
- 第 3 步：`[PASS] 方向 1：...` 与 `[PASS] 方向 2：...` 两行判定。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| ros2 端完全看不到话题 | 三前提逐项核对：类型名是否 `set_name`（注册前）、话题是否带 `rt/` 全名、域号是否 0（`YOMKDDS_DDS_DOMAIN_ID` 可能把缺省域改成非 0） |
| ros2 → YomkDds 方向收到 0 条 | **发现时序假失败**：VOLATILE 不回放，publisher 建好后立即 publish 落在匹配完成前——rclpy/rqt 侧建 pub 后先等待约 2s 再发，或先启订阅端 |
| echo 有 requested QoS 报错 | 发布端用 `ros2_default_publisher()`（RELIABLE offered）对 `ros2 topic echo` 任意 requested 可匹配，无需额外参数 |
| 订阅端 RELIABLE 版收不到 BEST_EFFORT 话题 | 匹配矩阵约束——订阅端换 `ros2_default_subscriber()`（BEST_EFFORT requested 匹配任意 offered） |
| set_name 后仍然类型不匹配 | 改名发生在主题注册之后——须类型对象构造后、注册前调用 |
| 脚本退出码 2 | ROS2 环境不可用——先 source 或安装 ROS2 后重跑 |

## 延伸阅读

- set_name 语义与不对称改名实测行为：[../features/ros2-interop.md](../features/ros2-interop.md)
- QoS 底座与匹配矩阵：[qos-tutorial.md](./qos-tutorial.md)

返回[手册入口](./README.md)。
