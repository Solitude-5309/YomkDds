#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_ros2_interop_pub.py —— ROS2 互通发布端示例（ros2 topic echo 验收）：
set_name 直改类型名为 ROS2 约定名 std_msgs::msg::dds_::String_ + "rt/" 话题
前缀 + ROS2 发布端默认底座 QoS，1Hz 持续发布

ROS2 互通发布端：演示 与 ROS2（Humble 等）同域互通 的发布侧代码流程——域 0
对齐 ROS2 默认域，话题名带 rt/ 前缀（rmw_fastrtps 对 ROS2 语义话题名自动加
rt/ 前缀生成实际 DDS 话题名），QoS 用 ROS2 发布端默认底座（RELIABLE offered
对 ros2 topic echo 任意 requested 可匹配）。
验收方式：另开终端运行 ros2 topic echo /chatter_interop std_msgs/msg/String
（或 rclpy 订阅同话题），逐条打印即互通成功；Ctrl+C/SIGTERM 清理退出。
"""

import os
import signal
import sys
import threading
import time

# 安装树导入引导：固定从 $YOMK_PREFIX_PATH（缺省 /opt/yomk）site-packages 导入
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server                        # noqa: E402
from yomk.msgs.server import ResStatus                # noqa: E402
from yomk.msgs.dds import DDSQosProfile               # noqa: E402
from yomk.dds import YomkDdsHandler, dds              # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd            # noqa: E402

TAG = "ExampleRos2InteropPub"
g_stop = threading.Event()   # SIGINT/SIGTERM 退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点（域 0 对齐 ROS2 默认域）
    resp = dds().node("interop_pub").domain(0).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 类型对象注册前 set_name 成 ROS2 约定名；QoS 用 ROS2 发布端默认底座
    pub_type = YomkDdsStd.MStringPubSubType()
    pub_type.set_name("std_msgs::msg::dds_::String_")
    resp = dds().node("interop_pub").topic("rt/chatter_interop").type(
        pub_type).qos(DDSQosProfile.ros2_default_publisher()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("interop_pub").remove()
        return 1

    # 3. 1Hz 持续发布（Ctrl+C/SIGTERM 置位 g_stop 后跳出，清理退出）
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    time.sleep(1.0)   # 等待 discovery
    seq = 0
    msg = YomkDdsStd.MString()
    while not g_stop.is_set():
        msg.data(f"interop hello {seq}")
        seq += 1
        resp = dds().node("interop_pub").topic("rt/chatter_interop").data(
            msg).publish()
        if resp.status != ResStatus.Succeeded:
            print(f"[{TAG}] [SEND] publish failed")
        else:
            print(f"[{TAG}] [SEND] {msg.data()}")
        time.sleep(1.0)

    # 4. 退出前显式销毁节点
    resp = dds().node("interop_pub").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
