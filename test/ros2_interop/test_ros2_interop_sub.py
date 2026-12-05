#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_ros2_interop_sub.py —— 真机互通回归判定程序·订阅端（run_ros2_interop.sh 驱动）

测试设施定位（examples 的 example_ros2_interop_sub.py 为面向用户的教学示例，
判定职责归本目录）：域 0 建节点 + MStringPubSubType set_name 成 ROS2 约定名
（std_msgs::msg::dds_::String_）订阅 rt/chatter_interop_rev（ros2_default_
subscriber 底座），逐条打印 "[RECV] ..."，收满 3 条即退出（回调置位退出标志
立即生效，延迟窗内多余消息不打印；未收满由脚本兜底 SIGINT 后以退出码 1 反映，
单独运行时 Ctrl+C 退出）。

对跑协议（run_ros2_interop.sh）：
  方向 2：ros2 topic pub /chatter_interop_rev -r 1 → 本程序（判定 ROS2→YomkDds）
  （与本目录 pub 判定程序不互通：两者分别只与 ROS2 CLI 对跑，判定口径见
  脚本头注释）

话题名口径：rmw_fastrtps 对 ROS2 语义话题名加 rt/ 前缀生成实际 DDS 话题名，
YomkDds 端直接用 rt/ 形态注册（互通三要素之一）。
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

TAG = "TestRos2InteropSub"
g_stop = threading.Event()   # SIGINT/SIGTERM 退出标志
received = [0]               # 已收条数（收满 3 条即退出）


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    # handler 注册：dds() builder 底层 api_request 依赖 /YomkDdsHandler 服务
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 创建节点（域 0 对齐 ROS2 默认域）
    resp = dds().node("interop_sub").domain(0).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 回调：逐条打印 [RECV]，收满 3 条置退出标志立即生效（不等轮询周期，
    # 避免多收）；退出延迟窗内的多余消息（三路 pub 仍在发）不再打印/计数
    def on_message(msg):
        if received[0] >= 3:
            return
        received[0] += 1
        print(f"[RECV] {msg.data()}", flush=True)
        if received[0] >= 3:
            g_stop.set()

    # 类型对象注册前 set_name 成 ROS2 约定名；QoS 用 ROS2 订阅端默认底座
    # （BEST_EFFORT requested 对任意 offered 含 ros2 topic pub 的 RELIABLE
    # 均可匹配）
    sub_type = YomkDdsStd.MStringPubSubType()
    sub_type.set_name("std_msgs::msg::dds_::String_")
    resp = dds().node("interop_sub").topic("rt/chatter_interop_rev").type(
        sub_type).sub_cb(on_message).qos(
        DDSQosProfile.ros2_default_subscriber()).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("interop_sub").remove()
        return 1

    # 收满 3 条即退出（回调置位 g_stop 立即生效；未收满由脚本兜底 SIGINT）
    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)
    while not g_stop.is_set():
        time.sleep(0.1)

    # 退出前显式销毁节点；收满 3 条返回 0，未收满返回 1 供脚本判定
    resp = dds().node("interop_sub").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0 if received[0] >= 3 else 1


if __name__ == "__main__":
    sys.exit(main())
