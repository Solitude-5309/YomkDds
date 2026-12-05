#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_ros2_interop_pub.py —— ROS2 互通判定：YomkDds pub → ROS2 收
（对齐 main 分支 ros2_interop/TestRos2InteropPub 判定程序）

判定口径（与 main 逐字同款）：域 0 建节点 interop_pub + MStringPubSubType
set_name 成 ROS2 约定名（std_msgs::msg::dds_::String_，类型对象注册前
改名）+ 注册 rt/chatter_interop（ros2_default_publisher 底座）+ 1Hz 发布
"hello ros2 N"（N 递增）→ ROS2 端收到 ≥1 条即通过（echo 判定口径）。

对跑端：本机 rclpy 订阅 /chatter_interop。话题名口径：rmw_fastrtps 对
ROS2 语义话题名加 rt/ 前缀生成实际 DDS 话题名，YomkDds 端直接用 rt/
形态注册（互通三要素之一，与 main 同款）。

用法：
  python3 test/ros2_interop/test_ros2_interop_pub.py
退出码：0 = 判定通过；1 = 失败；2 = ROS2 环境不可用（rclpy/std_msgs
缺失时提示安装，不静默——对齐 main 驱动脚本口径）。
不入常规回归树：ROS2 环境非通用依赖，独立可跑（对齐 main ctest 树不含
ros2_interop、由 run_ros2_interop.sh 手动驱动的口径）。
"""

import os
import sys
import time

# 安装树导入引导：固定从 $YOMK_PREFIX_PATH（缺省 /opt/yomk）site-packages 导入
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server                         # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import DDSQosProfile                # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402

# ROS2 环境预检（对齐 main 驱动脚本：缺失时 exit 2 并提示安装，不静默）
try:
    import rclpy                                       # noqa: E402
    from std_msgs.msg import String as RosString       # noqa: E402
except ImportError as e:
    print(f"[FAIL] ROS2 环境不可用（import rclpy/std_msgs 失败: {e}）")
    print("       本文件验证 YomkDds 与 ROS2 的 DDS 层互通，须先安装 ROS2")
    print("       （Ubuntu 22.04 示例：sudo apt install ros-humble-desktop），")
    print("       安装后重跑：python3 test/ros2_interop/test_ros2_interop_pub.py")
    sys.exit(2)

# ROS2 约定类型名与互通话题（与 main 判定程序逐字同款）
K_ROS_TYPE_NAME = "std_msgs::msg::dds_::String_"
RT_TOPIC = "rt/chatter_interop"

FAILURES = []


def check(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    line = f"[{tag}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    if not ok:
        FAILURES.append(name)


def main():
    rclpy.init()
    server().async_thread(1).init()
    # handler 注册：dds() builder 底层 api_request 依赖 /YomkDdsHandler 服务
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()
    try:
        r1 = dds().node("interop_pub").domain(0).create()
        check("建节点 Succeeded/ok",
              r1.status == ResStatus.Succeeded and r1.msg == "ok", str(r1))
        if r1.status != ResStatus.Succeeded:
            return 1
        # 类型对象注册前 set_name 成 ROS2 约定名（与 main 同款时序）
        pub_type = YomkDdsStd.MStringPubSubType()
        pub_type.set_name(K_ROS_TYPE_NAME)
        r2 = dds().node("interop_pub").topic(RT_TOPIC).type(pub_type).qos(
            DDSQosProfile.ros2_default_publisher()).create_pub()
        check("rt/chatter_interop 注册 Succeeded/ok（ROS2 底座）",
              r2.status == ResStatus.Succeeded and r2.msg == "ok", str(r2))
        if r2.status != ResStatus.Succeeded:
            dds().node("interop_pub").remove()
            return 1

        rclpy_node = rclpy.create_node("interop_echo_probe")
        got = []
        rclpy_node.create_subscription(
            RosString, "/chatter_interop",
            lambda m: got.append(m.data), 10)
        # 1Hz 发布 30 条（判到即止）；每条后 spin 收流窗（echo 判定口径：收到 ≥1 条）
        send_n = 0
        m = YomkDdsStd.MString()
        for i in range(30):
            m.data(f"hello ros2 {i}")
            rp = dds().node("interop_pub").topic(RT_TOPIC).data(m).publish()
            if rp.status == ResStatus.Succeeded:
                send_n += 1
                print(f"[SEND ] hello ros2 {i}")
            for _ in range(10):   # 1Hz 节奏内穿插 spin 收流
                rclpy.spin_once(rclpy_node, timeout_sec=0.1)
                if got:
                    break
            if got:
                break
        check("YomkDds pub → ROS2 rclpy 订阅收到（set_name 新名互通）",
              len(got) > 0 and send_n > 0,
              f"pub {send_n} 条 / rclpy 收 {len(got)} 条: {got[:2]}")
        rclpy_node.destroy_node()
        rp = dds().node("interop_pub").remove()
        check("清理节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
    finally:
        server().shutdown()
        rclpy.shutdown()

    if FAILURES:
        print(f"\n互通判定存在失败: {FAILURES}")
        return 1
    print("\n==== YomkDds pub → ROS2 收判定 PASS ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
