#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_yomk_dds_pub.py —— 最小发布端示例：pub_node 注册发布主题 hello_world
（MString），1Hz 持续发布直至 Ctrl+C 退出（退出前 remove() 清理）

发布端示例：演示 创建节点 → 注册 MString 发布主题 → 每隔 1s 发布一条 → 收到
Ctrl+C 退出信号后停止发布并销毁节点 的代码流程。
节点域号缺省取环境变量 YOMKDDS_DDS_DOMAIN_ID（无/非法回落 0；仅同域节点互通）。
跨进程运行方式：与 example_yomk_dds_sub.py 配对，先启订阅端再启发布端（顺序
任意），两进程同域即可互通；Ctrl+C 停止发布并清理退出。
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

TAG = "ExampleYomkDdsPub"
g_stop = threading.Event()   # SIGINT（Ctrl+C）退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点：域号缺省取环境变量 YOMKDDS_DDS_DOMAIN_ID，nodeName 唯一
    resp = dds().node("pub_node").create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 注册发布主题
    resp = dds().node("pub_node").topic("hello_world").type(
        YomkDdsStd.MStringPubSubType()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("pub_node").remove()
        return 1

    # 3. 等待 DDS discovery 完成后，每隔 1s 发布一次，直到收到 Ctrl+C 退出信号
    signal.signal(signal.SIGINT, _on_signal)
    time.sleep(1.0)
    total = 0   # 已发布条数（含失败，作消息序号）
    fail_count = 0
    msg = YomkDdsStd.MString()
    while not g_stop.is_set():
        msg.data(f"hello world {total}")
        resp = dds().node("pub_node").topic("hello_world").data(msg).publish()
        if resp.status != ResStatus.Succeeded:
            fail_count += 1
            print(f"[{TAG}] [SEND] publish failed: {msg.data()} "
                  f"status={resp.status}")
        else:
            print(f"[{TAG}] [SEND] {msg.data()}")
        total += 1
        time.sleep(1.0)

    # 4. 退出前显式销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
    print(f"[{TAG}] publish done: total={total} failed={fail_count}")
    resp = dds().node("pub_node").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 1 if fail_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
