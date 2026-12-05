#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_discover_server_pub.py —— 发现服务器直配发布端示例：ds_pub_node 发布
ds_hello_world（MString，1Hz），配合 scripts/yomkdds_launch_discover_server.sh
与发现服务器环境变量实现多播受限场景互通

发现服务器示例·发布端：演示 跨域经发现服务器互通 的发布侧代码流程——节点域
id 显式 100，以 CLIENT 角色直配发现服务器，与域 id 200 的
example_discover_server_sub.py 互通（DS 模式下 server 不校验域 id）。
直配串经环境变量自动填入（node().create() 缺省形态，域号/直配串全缺省读 env
——本示例域号显式 100，直配串取 env）：
  export YOMKDDS_USE_DISCOVER_SERVER=true
  export YOMKDDS_UDP_DISCOVER_SERVERS=127.0.0.1:11811   # 须与
          # yomkdds_launch_discover_server.sh 启动的 server 一致；TCP 场景改用
          # YOMKDDS_TCP_DISCOVER_SERVERS
未配置时回落多播发现，本示例跨域 100/200 场景将无法互通，运行前务必先 export。
三终端运行方式：先启动发现服务器（bash scripts/yomkdds_launch_discover_server.sh），
再分别运行本端与订阅端（顺序任意）。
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

TAG = "ExampleDiscoverServerPub"
g_stop = threading.Event()   # SIGINT（Ctrl+C）退出标志


def _on_signal(_sig, _frame):
    g_stop.set()


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点：域 id 显式 100（DS 模式下可与对端异域）；省略双通道尾参 →
    #    直配串自动取环境变量（总开关开启时生效，participant 以 CLIENT 发现协议运行）
    resp = dds().node("ds_pub_node").domain(100).create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 注册发布主题
    resp = dds().node("ds_pub_node").topic("ds_hello_world").type(
        YomkDdsStd.MStringPubSubType()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("ds_pub_node").remove()
        return 1

    # 3. 等待经发现服务器完成 discovery 后，每隔 1s 发布一次，直到 Ctrl+C 退出
    signal.signal(signal.SIGINT, _on_signal)
    time.sleep(1.0)
    total = 0   # 已发布条数（含失败，作消息序号）
    fail_count = 0
    msg = YomkDdsStd.MString()
    while not g_stop.is_set():
        msg.data(f"hello world {total}")
        resp = dds().node("ds_pub_node").topic("ds_hello_world").data(
            msg).publish()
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
    resp = dds().node("ds_pub_node").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 1 if fail_count > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
