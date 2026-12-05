#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_discover_server_sub.py —— 发现服务器直配订阅端示例：ds_sub_node 订阅
ds_hello_world（MString，回调打印），配合 scripts/yomkdds_launch_discover_server.sh
与发现服务器环境变量实现多播受限场景互通

发现服务器示例·订阅端：演示 跨域经发现服务器互通 的订阅侧代码流程——节点域
id 显式 200，以 CLIENT 角色直配发现服务器，与域 id 100 的
example_discover_server_pub.py 互通（DS 模式下 server 不校验域 id）。
直配串经环境变量自动填入（node().create() 缺省形态，域号/直配串全缺省读 env
——本示例域号显式 200，直配串取 env）：
  export YOMKDDS_USE_DISCOVER_SERVER=true
  export YOMKDDS_UDP_DISCOVER_SERVERS=127.0.0.1:11811   # 须与
          # yomkdds_launch_discover_server.sh 启动的 server 一致；TCP 场景改用
          # YOMKDDS_TCP_DISCOVER_SERVERS
未配置时回落多播发现，本示例跨域 100/200 场景将无法互通，运行前务必先 export。
三终端运行方式：先启动发现服务器（bash scripts/yomkdds_launch_discover_server.sh），
再分别运行本端与发布端（顺序任意），Ctrl+C 退出并打印总收条数。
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

TAG = "ExampleDiscoverServerSub"
g_stop = threading.Event()   # SIGINT（Ctrl+C）退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点：域 id 显式 200（DS 模式下可与对端异域）；省略双通道尾参 →
    #    直配串自动取环境变量（总开关开启时生效，participant 以 CLIENT 发现协议运行）
    resp = dds().node("ds_sub_node").domain(200).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 注册订阅主题：收到消息时回调 onMessage（消息实例仅回调期间有效）
    received = [0]

    def on_message(msg):
        received[0] += 1
        print(f"[{TAG}] [RECV] {msg.data()}")

    resp = dds().node("ds_sub_node").topic("ds_hello_world").type(
        YomkDdsStd.MStringPubSubType()).sub_cb(on_message).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("ds_sub_node").remove()
        return 1

    # 3. 监听 Ctrl+C，主循环等待退出信号
    signal.signal(signal.SIGINT, _on_signal)
    print(f"[{TAG}] subscribing ds_hello_world, press Ctrl+C to exit")
    while not g_stop.is_set():
        time.sleep(1.0)

    # 4. 退出前显式销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
    print(f"[{TAG}] received total={received[0]} messages")
    resp = dds().node("ds_sub_node").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
