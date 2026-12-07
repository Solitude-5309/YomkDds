# 功能文档：ROS2 互通（set_name 类型名直改）

> **本文档覆盖范围**：与 ROS2（Humble 等）同域互通的实现机制（类型对象 `set_name` 直改）、三个互通前提（类型名 / 话题名 / QoS）、不对称改名的实测行为、验收方式与 `test/run_ros2_interop.sh` 回归脚本。底座 QoS 语义主责在 [qos-profiles.md](./qos-profiles.md)；操作步骤见手册 [ros2-interop-tutorial.md](../manual/ros2-interop-tutorial.md)。

## 一、功能定位

YomkDds 发布订阅与 ROS2 节点可以**同域同类型互通**：两侧都是标准 DDS 参与者，互通前提只有三个——类型名、话题名、QoS 匹配。YomkDds 侧无专门互通端点，全部通过编程约定达成：

```mermaid
flowchart LR
    Y["YomkDds 程序<br>（域 0）"] <-->|"类型名 std_msgs::msg::dds_::String_<br>话题 rt/chatter_interop<br>ROS2 底座 QoS"| R["ROS2 节点<br>（rmw_fastrtps）"]
```

## 二、能力清单（互通三前提）

| 前提 | ROS2 侧约定 | YomkDds 侧做法 |
|---|---|---|
| 类型名 | rmw_fastrtps 生成 `std_msgs::msg::dds_::String_` 形态 | 类型对象**构造后、注册前** `set_name("std_msgs::msg::dds_::String_")` 直改 |
| 话题名 | ROS2 语义话题 `/chatter_interop` 经 rmw_fastrtps 自动加 `rt/` 前缀成实际 DDS 话题 `rt/chatter_interop` | 注册主题时直接写全名 `topic("rt/chatter_interop")` |
| QoS | ROS2 默认底座（发布 RELIABLE/VOLATILE，订阅 BEST_EFFORT/VOLATILE） | `DDSQosProfile.ros2_default_publisher()` / `ros2_default_subscriber()` / `ros2_sensor_data()` |
| 域号 | ROS2 默认域 0 | `dds().node(n).domain(0).create()` 显式对齐 |

## 三、使用方式概述

```python
from yomk.msgs.dds import DDSQosProfile

# 创建节点（域 0 对齐 ROS2 默认域）
dds().node("interop_pub").domain(0).create()

# 类型对象注册前 set_name 成 ROS2 约定名；话题名带 rt/ 前缀；QoS 用 ROS2 发布端默认底座
pub_type = YomkDdsStd.MStringPubSubType()
pub_type.set_name("std_msgs::msg::dds_::String_")
dds().node("interop_pub").topic("rt/chatter_interop").type(pub_type) \
     .qos(DDSQosProfile.ros2_default_publisher()).create_pub()

msg = YomkDdsStd.MString()
msg.data("hello ros2")
dds().node("interop_pub").topic("rt/chatter_interop").data(msg).publish()
```

订阅端同理：`set_name` 后用 `ros2_default_subscriber()` 底座注册 `rt/chatter_interop` 订阅（examples/example_ros2_interop_pub.py 与 example_ros2_interop_sub.py 为完整可运行对照）。

## 四、参数与约束

### 4.1 set_name 语义（实测固化，test/yomk_dds_handler/test_yomk_dds_set_naming.py）

- `set_name` 必须在类型对象**构造后、主题注册前**调用（注册后改名不追溯发现数据）。
- 原始类型名：`yomk::dds_idl::std_msgs::MString`（`get_name()` 读回）；改名后 `get_type_name()` 直读回新名（发现名即新名）。
- **对称改名（两端都 set_name 新名）**：端到端收流，改名即通。
- **不对称改名（仅 pub 端 set_name 新名、sub 端保持原名）**：实测**仍可互通**——两端 Fast DDS 3.x 均携带 TypeInformation，EDP 按 tid/TypeObject 兼容性匹配而 tid 与名字无关（set_name 改名在 Fast DDS 内部对跑不隔离）。
- 与 ROS2 互通时按 ROS2 约定名对称改名（YomkDds 侧与 ROS2 侧类型名一致），不依赖不对称行为。

### 4.2 QoS 匹配

- ROS2 互通发布端用 `ros2_default_publisher()`：RELIABLE offered 对 `ros2 topic echo` 任意 requested 可匹配。
- ROS2 互通订阅端用 `ros2_default_subscriber()`：BEST_EFFORT requested 对任意 offered 均可匹配（含 `ros2 topic pub` 与 YomkDds 发布端的 RELIABLE）。
- 匹配矩阵语义详见 [qos-profiles.md](./qos-profiles.md)。

## 五、错误与边界行为

| 现象 | 归因 |
|---|---|
| ros2 端订阅不到 / 本端收不到 | 逐项核对三前提：类型名是否 set_name 成 ROS2 约定名、话题是否带 rt/ 全名、QoS 底座与对端 requested/offered 是否匹配 |
| 完全无发现流量 | 域号未对齐（ROS2 默认域 0，YomkDds 缺省经 `YOMKDDS_DDS_DOMAIN_ID` 可能非 0） |
| set_name 时机过晚（注册后改） | 发现数据已按原名生成，改名不追溯——须构造后、注册前调用 |

互通验证以 ROS2 CLI（`ros2 topic echo/pub`）与收流计数为准。

## 六、与其他功能的关系

- 底座 QoS 三档定义与哨兵语义：[qos-profiles.md](./qos-profiles.md)
- 类型工程（`yomk.dds_idl.std_msgs`）来自 IDL 安装链：手册 [idl-type-install.md](../manual/idl-type-install.md)

## 七、教程链接

- 与 ros2 CLI 双向收发实操与真机回归脚本：[ros2-interop-tutorial.md](../manual/ros2-interop-tutorial.md)

返回[功能文档入口](./README.md)。
