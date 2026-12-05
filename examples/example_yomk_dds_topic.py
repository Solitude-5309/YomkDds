#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_yomk_dds_topic.py —— 同节点同主题自发自收示例（dds_demo_topic，MString）

单进程完整流程示例：同一节点内注册发布与订阅主题，发布 5 条 MString 并在订阅
回调中接收打印，最后销毁节点。覆盖 create_node / create_pub_topic /
create_sub_topic / publish / delete_node 全流程；运行前先查看版本。

运行：python3 examples/example_yomk_dds_topic.py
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

from yomk.server import server                        # noqa: E402
from yomk.msgs.server import ResStatus                # noqa: E402
from yomk.dds import YomkDdsHandler, dds              # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd            # noqa: E402

TAG = "ExampleYomkDdsTopic"


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 查看版本（链式 version() 返回 Response，data 位为版本字符串）
    print(f"[{TAG}] === YomkDdsHandler::getVersion ===")
    vresp = dds().version()
    if vresp.status == ResStatus.Succeeded:
        print(f"[YomkDdsHandler] {vresp.data}")
    else:
        print(f"[{TAG}] getVersion failed: {vresp.msg}")

    # 1. 创建节点（每节点一个独立 DDS 参与者）
    print(f"[{TAG}] === YomkDdsHandler::createNode ===")
    resp = dds().node("node0").create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 注册发布主题
    print(f"[{TAG}] === YomkDdsHandler::createPubTopic ===")
    resp = dds().node("node0").topic("dds_demo_topic").type(
        YomkDdsStd.MStringPubSubType()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("node0").remove()
        return 1

    # 3. 注册订阅主题：回调中累加计数并记录最后一条消息（消息实例仅回调期间有效）
    print(f"[{TAG}] === YomkDdsHandler::createSubTopic ===")
    received = []
    last_msg = [""]

    def on_message(msg):
        last_msg[0] = msg.data()
        received.append(msg.data())
        print(f"[{TAG}] [RECV] 收到消息: {msg.data()}")

    resp = dds().node("node0").topic("dds_demo_topic").type(
        YomkDdsStd.MStringPubSubType()).sub_cb(on_message).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("node0").remove()
        return 1

    # 4. 等待 DDS discovery 完成后发布 5 条消息
    print(f"[{TAG}] === YomkDdsHandler::publish ===")
    time.sleep(1.0)
    msg = YomkDdsStd.MString()
    for i in range(5):
        msg.data(f"Hello YomkDdsHandler {i}")
        resp = dds().node("node0").topic("dds_demo_topic").data(msg).publish()
        if resp.status != ResStatus.Succeeded:
            print(f"[{TAG}] [SEND] 发布失败: {msg.data()} status={resp.status}")
            break
        print(f"[{TAG}] [SEND] 发布消息: {msg.data()}")
        time.sleep(0.1)

    # 5. 等待接收完成（首条消息可能因 discovery 时序丢失），打印接收统计
    time.sleep(1.0)
    print(f"[{TAG}] [RESULT] 接收={len(received)}/5 最后一条={last_msg[0]}")

    # 6. 退出前销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
    print(f"[{TAG}] === YomkDdsHandler::deleteNode ===")
    resp = dds().node("node0").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
