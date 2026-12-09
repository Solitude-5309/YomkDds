# -*- coding: utf-8 -*-
"""借出/归还缓冲测试（分类对齐 main 分支 TestYomkDdsLoan）。

覆盖（编号沿用既有调研映射；L10/L11 自节点生命周期测试迁入，归属本文件）：
  LA  loan 类型差异与守卫（服务层形态，对齐 main Part A：loan_plain(MInt32)
      注册/loan_nonplain(MString) 注册 → 删除节点；绑定能力差异告知：
      main plain loan Succeeded + sample 非空 + return_loan Succeeded、非 plain
      RETCODE_ILLEGAL_OPERATION → Failed；本实现绑定 Fast-DDS-python 2.6.1
      未暴露可用借出/归还通道（loan_sample void*& 出参无可写引用类型、
      discard_loan 未暴露）→ plain/非 plain 同为 Failed 逐字，类型差异
      语义不适用，拒绝路径逐字对齐）；
  LB  loan 端到端回退路径（服务层形态，对齐 main Part B：sub callback +
      5 轮借出→发布→收流 (0,5]；本实现借出恒 None → 判空回退
      data(d).publish() 常规序列化路径 5 条全 Succeeded + 收 (0,5]；
      自 L10 回退端到端迁入）；
  LC  loan/return_loan 守卫矩阵（对齐 main Part C：loan 未注册主题/
      return_loan null sample/return_loan 未注册主题 → 失败逐字；
      自 L11 逐字守卫迁入 + builder 侧形态）。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))) + "/src")

from yomk.server import server, _facade                # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import (CreateNodeRequest, CreatePubTopicRequest,  # noqa: E402
                           CreateSubTopicRequest, PublishRequest,
                           LoanRequest, ReturnLoanRequest)
from yomk.msgs import String                           # noqa: E402  delete_node 载荷
from yomk.url.dds import (CREATE_NODE, CREATE_PUB_TOPIC, CREATE_SUB_TOPIC,  # noqa: E402
                          PUBLISH, DELETE_NODE, LOAN, RETURN_LOAN)
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402  idl/std_msgs.idl 生成的类型模块
import fastdds                                         # noqa: E402  独立订阅方

FAILURES = []


def check(name, ok, detail=""):
    if ok:
        print(f"[PASS] {name}" + (f" — {detail}" if detail else ""))
    else:
        FAILURES.append(name)
        print(f"[FAIL] {name} — {detail}")


def main():
    handler = None
    try:
        server().async_thread(1).init()
        handler = YomkDdsHandler(server().instance())
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- LA：loan 类型差异与守卫（服务层形态，对齐 main Part A；
        # 绑定能力差异告知：main plain loan Succeeded + sample 非空 + return_loan
        # Succeeded、非 plain RETCODE_ILLEGAL_OPERATION → Failed；本实现绑定未暴露
        # 借出/归还通道 → plain/非 plain 同为 Failed 逐字，类型差异语义
        # 不适用）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="loan_node",
                                           domain_id=200))
        check("LA 创建 loan_node(domain 200) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="loan_node", topic_name="loan_plain",
                type=YomkDdsStd.MInt32PubSubType()))
        check("LA create_pub_topic loan_plain(MInt32,plain) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            LOAN, LoanRequest(node_name="loan_node", topic_name="loan_plain"))
        check("LA loan plain MInt32 → Failed 逐字（绑定缺借出通道；"
              "main 形态 Succeeded+sample 非空，能力差异告知）",
              rp.status == ResStatus.Failed
              and rp.msg == "loan [loan_plain] failed on node [loan_node]",
              repr(rp.msg))
        rp = _facade.api_request(
            RETURN_LOAN, ReturnLoanRequest(
                node_name="loan_node", topic_name="loan_plain",
                sample=object()))
        check("LA return_loan → Failed 逐字（绑定缺归还通道；"
              "main 形态归还成功 Succeeded，能力差异告知）",
              rp.status == ResStatus.Failed
              and rp.msg
              == "returnLoan [loan_plain] failed on node [loan_node]",
              repr(rp.msg))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="loan_node", topic_name="loan_nonplain",
                type=YomkDdsStd.MStringPubSubType()))
        check("LA create_pub_topic loan_nonplain(MString,非plain) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            LOAN, LoanRequest(node_name="loan_node",
                              topic_name="loan_nonplain"))
        check("LA loan 非 plain MString → Failed 逐字（main 形态"
              "RETCODE_ILLEGAL_OPERATION → Failed 回退普通发布；本实现统一为"
              "绑定缺通道，拒绝路径对齐）",
              rp.status == ResStatus.Failed
              and rp.msg
              == "loan [loan_nonplain] failed on node [loan_node]",
              repr(rp.msg))
        rp = _facade.api_request(DELETE_NODE, String(value="loan_node"))
        check("LA 删除 loan_node Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- LB：loan 端到端回退路径（服务层形态，对齐 main Part B；
        # 本实现借出恒 None → 判空回退 data(d).publish() 常规序列化路径；
        # 自 L10 回退端到端迁入）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="e2e_loan_node",
                                           domain_id=200))
        check("LB 创建 e2e_loan_node(domain 200) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="e2e_loan_node", topic_name="loan_e2e",
                type=YomkDdsStd.MInt32PubSubType()))
        check("LB create_pub_topic loan_e2e(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        got_lb = []

        def _lb_cb(m):
            got_lb.append(m.data())

        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="e2e_loan_node", topic_name="loan_e2e",
                type=YomkDdsStd.MInt32PubSubType(), callback=_lb_cb))
        check("LB create_sub_topic loan_e2e(callback) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t1
        _t1.sleep(1.0)   # 等发现匹配（main 同款 1s）
        # 5 轮：loan → 恒 None（绑定缺借出通道，main loanOk==5 不适用）→
        # 判空回退 data(m).publish()
        loan_none = 0
        pub_ok = 0
        rp = None
        for i in range(5):
            rl = _facade.api_request(
                LOAN, LoanRequest(node_name="e2e_loan_node",
                                  topic_name="loan_e2e"))
            if rl.status == ResStatus.Failed:
                loan_none += 1   # 借出拒绝（差异告知路径）
            m = YomkDdsStd.MInt32()
            m.data(100 + i)
            rp = _facade.api_request(
                PUBLISH, PublishRequest(node_name="e2e_loan_node",
                                        topic_name="loan_e2e", data=m))
            if rp.status == ResStatus.Succeeded and rp.msg == "ok":
                pub_ok += 1
            _t1.sleep(0.1)
        check("LB loan 5 次 → 全部 Failed 逐字（绑定缺借出通道，判空回退；"
              "main 形态 loanOk==5，能力差异告知）",
              loan_none == 5, f"loan_none={loan_none} last={rl}")
        check("LB 回退 publish 5 条全部 Succeeded（常规序列化路径；"
              "main 形态 loan→publish 免序列化路径，能力差异告知）",
              pub_ok == 5, f"pub_ok={pub_ok} last={rp}")
        _t1.sleep(1.5)   # 等投递
        check("LB 回调收到消息数在 (0,5]（回退路径通用 take() 交付）",
              0 < len(got_lb) <= 5, f"received={len(got_lb)}")
        rp = _facade.api_request(DELETE_NODE, String(value="e2e_loan_node"))
        check("LB 删除 e2e_loan_node Succeeded/ok（析构 reader 停止回调）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- LC：loan/return_loan 守卫矩阵（服务层 + builder 侧形态，对齐
        # main Part C；自 L11 逐字守卫迁入）----
        rp = dds().node("lg_node").domain(200).create()
        check("LC 建点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # builder 侧：未注册主题借出 None（L10 迁入）
        s = dds().node("lg_node").topic("no_topic").loan()
        check("LC builder loan 未注册主题 → None（借出恒 None 形态）",
              s is None, repr(s))
        # 服务层：未注册主题借出失败逐字（对齐 main Failed/pubTopics_.find 失败）
        rp = _facade.api_request(
            LOAN, LoanRequest(node_name="lg_node", topic_name="no_topic"))
        check("LC 服务层 loan 未注册主题 Failed 逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "loan [no_topic] failed on node [lg_node]",
              repr(rp.msg))
        rp = dds().node("lg_node").topic("lg_t").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("LC 注册发布主题 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # builder 侧：已注册 plain 主题借出恒 None（L10 迁入；绑定缺借出通道，
        # 与未注册主题同形态）
        s = dds().node("lg_node").topic("lg_t").loan()
        check("LC builder loan 已注册 plain 主题 → None（绑定缺借出通道形态）",
              s is None, repr(s))
        # 服务层：null sample 归还失败逐字（对齐 main sample==null → Failed）
        rp = _facade.api_request(
            RETURN_LOAN, ReturnLoanRequest(node_name="lg_node",
                                           topic_name="lg_t", sample=None))
        check("LC 服务层 return_loan sample=null Failed 逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [lg_t] failed on node [lg_node]",
              repr(rp.msg))
        # 服务层：未注册主题归还失败逐字（对齐 main return 未注册 → Failed）
        rp = _facade.api_request(
            RETURN_LOAN, ReturnLoanRequest(node_name="lg_node",
                                           topic_name="no_topic",
                                           sample=object()))
        check("LC 服务层 return_loan 未注册主题 Failed 逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [no_topic] failed on node [lg_node]",
              repr(rp.msg))
        # builder 侧逐字矩阵（L11 迁入）：借出判空前置（无样本可归还）
        s11 = dds().node("lg_node").topic("lg_t").loan()
        check("LC builder 借出判空（无样本可归还）", s11 is None, repr(s11))
        rp = dds().node("lg_node").topic("lg_t").sample(
            object()).return_loan()
        check("LC builder 归还失败逐字（绑定缺归还通道）",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [lg_t] failed on node [lg_node]",
              repr(rp.msg))
        rp = dds().node("lg_node").topic("lg_t").return_loan()
        check("LC builder sample 未累积逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [lg_t] failed on node [lg_node]",
              repr(rp.msg))
        rp = dds().node("lg_node").topic("lg_x").sample(
            object()).return_loan()
        check("LC builder 未注册主题逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [lg_x] failed on node [lg_node]",
              repr(rp.msg))
        rp = dds().node("lg_node").remove()
        check("LC 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("lg_node").topic("lg_t").sample(
            object()).return_loan()
        check("LC builder 删除后未知名逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "node [lg_node] not exists", repr(rp.msg))
        # 服务层：删除后未知名逐字（main Part C 收尾形态）
        rp = _facade.api_request(
            LOAN, LoanRequest(node_name="lg_node", topic_name="lg_t"))
        check("LC 服务层删除后 loan 未知名逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "node [lg_node] not exists", repr(rp.msg))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n借出/归还缓冲测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
