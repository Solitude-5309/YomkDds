#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_yomk_dds_topic_loan.py —— loan 借出机制示例：loan_topic（MInt32，plain
类型）经链式 loan() 借出样本填值后发布；fallback_topic（MString，非 plain）对照
展示借出返回 None 的回退路径

loan 借出机制示例：演示 借出池内样本免序列化发布（仅 plain 类型可用）与 discard
归还（借出后不发布须归还缓冲），并对比 plain(MInt32) 与非 plain(MString) 的借出
差异；订阅端回调透明接收（消息实例仅回调期间有效）。
差异告知：绑定未暴露可用借出通道时 loan() 恒返回 None——业务判空即回退普通
发布路径（当前 Fast-DDS-python 绑定形态即为恒 None，本示例同时覆盖两条判空
回退路径）。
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

TAG = "ExampleYomkDdsTopicLoan"


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()

    # 1. 创建节点
    print(f"[{TAG}] === YomkDdsHandler::createNode ===")
    resp = dds().node("node0").create()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] create node failed: {resp.msg}")
        return 1

    # 2. 非 plain 类型 loan 回退演示：MString 含 string 成员不可 loan，借出返回 None
    print(f"[{TAG}] === loan fallback (non-plain MString) ===")
    resp = dds().node("node0").topic("fallback_topic").type(
        YomkDdsStd.MStringPubSubType()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("node0").remove()
        return 1
    loan_sample = dds().node("node0").topic("fallback_topic").loan()
    print(f"[{TAG}] 非 plain MString 借出样本="
          f"{'非空' if loan_sample is not None else 'None'}（预期为 None，"
          f"回退普通发布路径）")

    # 3. plain 类型 loan 全链路演示：MInt32 为纯基础类型
    print(f"[{TAG}] === loan publish (plain MInt32) ===")
    resp = dds().node("node0").topic("loan_topic").type(
        YomkDdsStd.MInt32PubSubType()).create_pub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register pub topic failed: {resp.msg}")
        dds().node("node0").remove()
        return 1

    # 订阅端透明走 reader loan：回调中打印收到的值并累计计数
    loan_received = [0]
    last_loan_value = [-1]

    def on_loan(msg):
        last_loan_value[0] = msg.data()
        loan_received[0] += 1
        print(f"[{TAG}] [RECV] 收到借出消息: {msg.data()}")

    resp = dds().node("node0").topic("loan_topic").type(
        YomkDdsStd.MInt32PubSubType()).sub_cb(on_loan).create_sub()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] register sub topic failed: {resp.msg}")
        dds().node("node0").remove()
        return 1

    # 4. 等待 DDS discovery 完成；借出 → 池内直接填值 → 发布
    # （每次 write 后中间件收回样本，须重新借出；借出返回 None 判空回退）
    time.sleep(1.0)
    for i in range(5):
        loan_sample = dds().node("node0").topic("loan_topic").loan()
        if loan_sample is None:
            print(f"[{TAG}] [SEND] 借出失败: 第 {i} 次 loan 返回 None"
                  f"（判空回退普通发布路径）")
            break
        loan_sample.data(100 + i)
        resp = dds().node("node0").topic("loan_topic").data(
            loan_sample).publish()
        if resp.status != ResStatus.Succeeded:
            print(f"[{TAG}] [SEND] 借出发布失败: {100 + i} "
                  f"status={resp.status}")
            break
        print(f"[{TAG}] [SEND] 借出发布: {100 + i}")
        time.sleep(0.1)

    # 5. 等待接收完成（首条消息可能因 discovery 时序丢失），打印接收统计
    time.sleep(1.0)
    print(f"[{TAG}] [RESULT] 接收={loan_received[0]}/5 "
          f"最后值={last_loan_value[0]}")

    # 6. discard 演示：借出后不发布须归还缓冲（否则池泄漏）
    print(f"[{TAG}] === discard loan ===")
    loan_sample = dds().node("node0").topic("loan_topic").loan()
    print(f"[{TAG}] 借出样本={'非空' if loan_sample is not None else 'None'}")
    if loan_sample is not None:
        resp = dds().node("node0").topic("loan_topic").sample(
            loan_sample).return_loan()
        if resp.status != ResStatus.Succeeded:
            print(f"[{TAG}] discard loan failed: {resp.msg}")

    # 7. 退出前销毁节点，确保 DDS 实体在 FastDDS 静态资源销毁前清理
    print(f"[{TAG}] === YomkDdsHandler::deleteNode ===")
    resp = dds().node("node0").remove()
    if resp.status != ResStatus.Succeeded:
        print(f"[{TAG}] delete node failed: {resp.msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
