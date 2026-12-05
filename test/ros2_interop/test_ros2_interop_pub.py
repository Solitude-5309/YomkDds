#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_ros2_interop_pub.py —— 真机互通回归判定程序·发布端（run_ros2_interop.sh 驱动）

测试设施定位（examples 的 example_ros2_interop_pub.py 为面向用户的教学示例，
判定职责归本目录）：域 0 建节点 + MStringPubSubType set_name 成 ROS2 约定名
（std_msgs::msg::dds_::String_，类型对象注册前改名）注册 rt/chatter_interop
（ros2_default_publisher 底座），发布内容 "hello ros2 N"（N 递增），1Hz 发布
30 条后正常退出（脚本 timeout 兜底）。

对跑协议（run_ros2_interop.sh）：
  方向 1：本程序 → ros2 topic echo /chatter_interop（判定 ROS2 收到）

话题名口径：rmw_fastrtps 对 ROS2 语义话题名加 rt/ 前缀生成实际 DDS 话题名，
YomkDds 端直接用 rt/ 形态注册（互通三要素之一）。

单独运行：Ctrl+C/SIGTERM 提前中断退出；判定口径由 run_ros2_interop.sh 驱动。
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

from yomk.server import server                  # noqa: E402
from yomk.msgs.server import ResStatus          # noqa: E402
from yomk.msgs.dds import DDSQosProfile         # noqa: E402
from yomk.dds import YomkDdsHandler, dds        # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd      # noqa: E402

TAG = "TestRos2InteropPub"
g_stop = threading.Event()   # SIGINT/SIGTERM 退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    # handler 注册：dds() builder 底层 api_request 依赖 /YomkDdsHandler 服务
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 创建节点（域 0 对齐 ROS2 默认域）
    resp = dds().node("interop_pub").domain(0).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 类型对象注册前 set_name 成 ROS2 约定名；QoS 用 ROS2 发布端默认底座
    # （RELIABLE offered 对 ros2 topic echo 任意 requested 均可匹配）
    pub_type = YomkDdsStd.MStringPubSubType()
    pub_type.set_name("std_msgs::msg::dds_::String_")
    resp = dds().node("interop_pub").topic("rt/chatter_interop").type(
        pub_type).qos(DDSQosProfile.ros2_default_publisher()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("interop_pub").remove()
        return 1

    # 1Hz 发布 30 条后正常退出（Ctrl+C 提前中断）
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    time.sleep(1)   # 等待 discovery
    msg = YomkDdsStd.MString()
    for i in range(30):
        if g_stop.is_set():
            break
        msg.data(f"hello ros2 {i}")
        rp = dds().node("interop_pub").topic("rt/chatter_interop").data(msg).publish()
        if rp.status != ResStatus.Succeeded:
            print(f"[{TAG}] [SEND] publish failed")
        else:
            print(f"[SEND] {msg.data()}", flush=True)
        time.sleep(1)

    # 退出前显式销毁节点
    resp = dds().node("interop_pub").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
