#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_yomk_dds_sub.py —— 最小订阅端示例：sub_node 注册订阅主题 hello_world
（MString），回调逐条打印直至 Ctrl+C 退出（退出前 remove() 清理）

订阅端示例：演示 创建节点 → 注册 MString 订阅主题（回调打印每条消息）→ 等待
Ctrl+C 退出 → 销毁节点 的代码流程。
节点域号缺省取环境变量 YOMKDDS_DDS_DOMAIN_ID，须与发布端同域方可互通。
跨进程运行方式：与 example_yomk_dds_pub.py 配对，先启订阅端再启发布端（顺序
任意），Ctrl+C 退出并打印总收条数。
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
from yomk.dds import YomkDdsHandler, dds              # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd            # noqa: E402

TAG = "ExampleYomkDdsSub"
g_stop = threading.Event()   # SIGINT（Ctrl+C）退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点：域号缺省取环境变量 YOMKDDS_DDS_DOMAIN_ID，须与发布端同域
    resp = dds().node("sub_node").create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 注册订阅主题：收到消息时回调 onMessage（消息实例仅回调期间有效）
    received = [0]

    def on_message(msg):
        received[0] += 1
        print(f"[{TAG}] [RECV] {msg.data()}")

    resp = dds().node("sub_node").topic("hello_world").type(
        YomkDdsStd.MStringPubSubType()).sub_cb(on_message).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("sub_node").remove()
        return 1

    # 3. 监听 Ctrl+C，主循环等待退出信号
    signal.signal(signal.SIGINT, _on_signal)
    print(f"[{TAG}] subscribing hello_world, press Ctrl+C to exit")
    while not g_stop.is_set():
        time.sleep(1.0)

    # 4. 退出前显式销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
    print(f"[{TAG}] received total={received[0]} messages")
    resp = dds().node("sub_node").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
