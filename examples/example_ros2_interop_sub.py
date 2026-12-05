#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_ros2_interop_sub.py —— ROS2 互通订阅端示例：set_name 直改类型名为
ROS2 约定名 std_msgs::msg::dds_::String_ + "rt/" 话题前缀 + ROS2 订阅端默认
底座 QoS，逐条打印直至 Ctrl+C/SIGTERM（退出打印总收条数）

ROS2 互通订阅端：演示 与 ROS2（Humble 等）同域互通 的订阅侧代码流程——域 0
对齐 ROS2 默认域，话题名带 rt/ 前缀，QoS 用 ROS2 订阅端默认底座（BEST_EFFORT
requested 对任意 offered 均可匹配，含 ros2 topic pub 与 YomkDds 发布端的
RELIABLE）。
验收方式：另开终端运行 ros2 topic pub /chatter_interop
std_msgs/msg/String "data: hello"（或 rclpy 发布同话题），本端逐条打印
[RECV]；Ctrl+C/SIGTERM 退出并打印总收条数。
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

TAG = "ExampleRos2InteropSub"
g_stop = threading.Event()   # SIGINT/SIGTERM 退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 创建节点（域 0 对齐 ROS2 默认域）
    resp = dds().node("interop_sub").domain(0).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 类型对象注册前 set_name 成 ROS2 约定名；QoS 用 ROS2 订阅端默认底座
    received = [0]

    def on_message(msg):
        received[0] += 1
        print(f"[{TAG}] [RECV] {msg.data()}")

    sub_type = YomkDdsStd.MStringPubSubType()
    sub_type.set_name("std_msgs::msg::dds_::String_")
    resp = dds().node("interop_sub").topic("rt/chatter_interop").type(
        sub_type).sub_cb(on_message).qos(
        DDSQosProfile.ros2_default_subscriber()).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("interop_sub").remove()
        return 1

    # 持续监听：收流回调逐条打印 [RECV]（不退出），Ctrl+C/SIGTERM 置位后收尾
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    while not g_stop.is_set():
        time.sleep(0.2)

    # 退出前显式销毁节点，打印总收条数
    resp = dds().node("interop_sub").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    print(f"[QUIT] received total={received[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
