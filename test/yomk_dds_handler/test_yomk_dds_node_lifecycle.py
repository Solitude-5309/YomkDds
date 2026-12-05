#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_node_lifecycle.py —— YomkDdsHandler 节点生命周期测试（真 DDS）

覆盖：
  L1  两形态建点（统一请求 / builder 链，域 0）→ Succeeded/"ok"，
      _nodes 登记一致，participant 节点名读回逐字；
  L2  重名拒绝（"node [x] already exists"，不新登记）；
  L3  建点失败回滚（monkeypatch 节点层 set_domain_id → 显式 teardown 回收，
      失败原因逐字回显，不登记）；
  L4  合法 UDP 直配串建点（discovery server 不在场，CLIENT 模式仍成功）；
  L5  teardown 幂等（成员全 None，重复调用无异常）；
  L6  builder 链删除（dds().node(name).remove()）→ teardown 释放 + 登记移除
      + 重删 not exists + 删除后节点名可复用重建；
  L7  发布主题注册（dds().node(name).topic(t).type(tp).create_pub()）→
      writer 建立与登记表、类型名读回（不重命名）、QoS 哨兵覆盖读回、
      主题重名拒绝、未累积 type 失败逐字、teardown 清表；
  L8  订阅主题注册（sub_cb(cb).create_sub()）→ 同进程发布方注入逐条回调
      收到、reader 登记与 QoS 读回、主题重名拒绝、未累积 type 失败逐字、
      未累积 callback Invalid 逐字（builder 侧拦截）、teardown 清表；
  L9  消息发布（data(d).publish()）→ 端到端同进程订阅方逐条收到、
      借用语义（write 后 caller 引用仍可读写）、未注册主题失败逐字、
      data 未累积失败逐字（无 builder 侧拦截，节点层失败）、删除节点后
      未知名逐字；
  L10 缓冲借出（loan()）→ 绑定缺借出通道恒 None（plain 主题/未注册
      主题/删除节点后一致）、判空回退 data(d).publish() 端到端
      （MInt32 plain 类型订阅方逐条收到）；
  L11 缓冲归还（sample(s).return_loan()）→ 绑定缺归还通道恒失败逐字
      （样本占位/未累积 sample/未注册主题一致）、借出判空前置（无样本
      可归还）、删除节点后未知名逐字。

真 DDS 说明：本测试创建真实 participant（域 0，含 CLIENT 模式直配），
资源随进程退出由 server().shutdown() 统一回收；L5 显式 teardown、L6 端点
删除（remove 链）分别验证节点级清理与登记移除路径。服务层守卫链（DDS-free）
归 test_yomk_dds_handler.py。

风格：与 test_yomk_dds_handler.py / test_fastdds.py 同构——check 函数 +
失败计数，逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
"""

import os
import sys

# 安装树导入引导：固定从 $YOMK_PREFIX_PATH（缺省 /opt/yomk）site-packages 导入
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server, _facade                # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import (CreateNodeRequest, DDSQosProfile,  # noqa: E402
                           DDSReliability)
from yomk.url.dds import CREATE_NODE                   # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
handler_mod = sys.modules["yomk.dds.YomkDdsHandler"]   # noqa: E402  模块对象（import as 会被包属性遮蔽）
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402  idl/std_msgs.idl 生成的类型模块
import fastdds                                         # noqa: E402  L8 发布方注入

FAILURES = []


def check(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    line = f"[{tag}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    if not ok:
        FAILURES.append(name)


def main():
    server().async_thread(1).init()
    # srv_ptr 形态注册：持 handler 引用以断言 _nodes 内部登记
    handler = YomkDdsHandler(server().instance())
    try:
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- L1：两形态建点（域 0，真 DDS）----
        r1 = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="req_node", domain_id=0))
        check("L1 统一请求建点 Succeeded/ok",
              r1.status == ResStatus.Succeeded and r1.msg == "ok", str(r1))
        r2 = dds().node("bld_node").domain(0).create()
        check("L1 builder 链建点 Succeeded/ok",
              r2.status == ResStatus.Succeeded and r2.msg == "ok", str(r2))

        check("L1 _nodes 登记 2 条", sorted(handler._nodes)
              == ["bld_node", "req_node"], str(list(handler._nodes)))
        for nm in ("req_node", "bld_node"):
            node = handler._nodes.get(nm)
            pname = node.participant_.get_qos().name() if node else None
            check(f"L1 [{nm}] 节点名读回一致", pname == nm, repr(pname))

        # ---- L2：重名拒绝 ----
        r3 = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="req_node", domain_id=0))
        check("L2 重名逐字", r3.status == ResStatus.Failed
              and r3.msg == "node [req_node] already exists", repr(r3.msg))
        check("L2 重名不新登记", len(handler._nodes) == 2,
              str(list(handler._nodes)))

        # ---- L3：失败回滚（monkeypatch 节点层，DDS-free 直调）----
        calls = {"teardown": 0}

        class FakeNode:
            def set_domain_id(self, domain_id, node_name="", spec=None):
                return "fake"

            def teardown(self):
                calls["teardown"] += 1

        real_node_cls = handler_mod.FastDDSNode
        handler_mod.FastDDSNode = FakeNode
        try:
            r4 = handler.create_node(
                CreateNodeRequest(node_name="bad_node", domain_id=0))
            check("L3 失败响应逐字", r4.status == ResStatus.Failed
                  and r4.msg == "create node [bad_node] failed: fake",
                  repr(r4.msg))
            check("L3 teardown 显式回收 1 次", calls["teardown"] == 1,
                  str(calls))
            check("L3 失败不登记", "bad_node" not in handler._nodes
                  and len(handler._nodes) == 2, str(list(handler._nodes)))
        finally:
            handler_mod.FastDDSNode = real_node_cls

        # ---- L4：合法 UDP 直配串建点（discovery server 不在场，CLIENT 模式）----
        r5 = dds().node("udp_node").domain(0).udp_ds("192.168.10.5:11811").create()
        check("L4 UDP 直配建点 Succeeded/ok",
              r5.status == ResStatus.Succeeded and r5.msg == "ok", str(r5))
        udp_node = handler._nodes.get("udp_node")
        check("L4 _nodes 登记 udp_node", udp_node is not None,
              str(list(handler._nodes)))

        # ---- L5：teardown 幂等 ----
        udp_node.teardown()
        check("L5 teardown 后成员全 None",
              udp_node.participant_ is None and udp_node.publisher_ is None
              and udp_node.subscriber_ is None,
              f"{udp_node.participant_}, {udp_node.publisher_}, "
              f"{udp_node.subscriber_}")
        udp_node.teardown()   # 重复调用应无异常（幂等）
        check("L5 重复 teardown 无异常", True)

        # ---- L6：builder 链删除（真 DDS）----
        r7 = dds().node("del_node").domain(0).create()
        check("L6 建点 Succeeded/ok",
              r7.status == ResStatus.Succeeded and r7.msg == "ok", str(r7))
        dn = handler._nodes.get("del_node")
        check("L6 _nodes 登记 del_node", dn is not None,
              str(list(handler._nodes)))
        r8 = dds().node("del_node").remove()
        check("L6 builder 链删除 Succeeded/ok",
              r8.status == ResStatus.Succeeded and r8.msg == "ok", str(r8))
        check("L6 teardown 释放（participant 为 None）",
              dn is not None and dn.participant_ is None,
              str(dn.participant_ if dn else None))
        check("L6 登记移除", "del_node" not in handler._nodes,
              str(list(handler._nodes)))
        r9 = dds().node("del_node").remove()
        check("L6 重删 not exists 逐字", r9.status == ResStatus.Failed
              and r9.msg == "node [del_node] not exists", repr(r9.msg))
        r10 = dds().node("del_node").domain(0).create()
        check("L6 删除后节点名可复用重建",
              r10.status == ResStatus.Succeeded and r10.msg == "ok", str(r10))
        r11 = dds().node("del_node").remove()   # 清理重建节点
        check("L6 清理重建节点",
              r11.status == ResStatus.Succeeded and "del_node"
              not in handler._nodes, str(r11))

        # ---- L7：发布主题注册（真 DDS）----
        r12 = dds().node("pub_node").domain(0).create()
        check("L7 建点 Succeeded/ok",
              r12.status == ResStatus.Succeeded and r12.msg == "ok", str(r12))
        pub_node = handler._nodes.get("pub_node")

        r13 = dds().node("pub_node").topic("t1").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("L7 builder 链注册 Succeeded/ok",
              r13.status == ResStatus.Succeeded and r13.msg == "ok", str(r13))
        info = pub_node._pub_topics.get("t1")
        check("L7 writer 登记表", info is not None
              and info["writer"] is not None and info["type"] is not None,
              str(list(pub_node._pub_topics)))
        check("L7 topic 共享表登记", "t1" in pub_node._topics,
              str(list(pub_node._topics)))
        check("L7 类型名读回（不重命名）",
              pub_node._topics["t1"].get_type_name()
              == "yomk::dds_idl::std_msgs::MString",
              repr(pub_node._topics["t1"].get_type_name()))

        r14 = dds().node("pub_node").topic("t2").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile.ros2_default_publisher()).create_pub()
        check("L7 ROS2 底座注册 Succeeded/ok",
              r14.status == ResStatus.Succeeded and r14.msg == "ok", str(r14))
        gq = pub_node._pub_topics["t2"]["writer"].get_qos()
        check("L7 QoS 哨兵覆盖读回（depth/reliability/durability）",
              gq.history().depth == 10 and gq.reliability().kind == 2
              and gq.durability().kind == 0,
              f"depth={gq.history().depth} rel={gq.reliability().kind} "
              f"dur={gq.durability().kind}")

        r15 = dds().node("pub_node").topic("t1").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("L7 主题重名逐字", r15.status == ResStatus.Failed
              and r15.msg == "createPubTopic [t1] failed on node [pub_node]",
              repr(r15.msg))
        r16 = dds().node("pub_node").topic("t3").create_pub()
        check("L7 未累积 type 逐字", r16.status == ResStatus.Failed
              and r16.msg == "createPubTopic [t3] failed on node [pub_node]",
              repr(r16.msg))

        r17 = dds().node("pub_node").remove()
        check("L7 删除节点 Succeeded/ok",
              r17.status == ResStatus.Succeeded and r17.msg == "ok", str(r17))
        check("L7 teardown 清登记表",
              pub_node._pub_topics == {} and pub_node._topics == {}
              and pub_node.participant_ is None,
              f"{pub_node._pub_topics}, {pub_node._topics}, "
              f"{pub_node.participant_}")

        # ---- L8：订阅主题注册（真 DDS，端到端回调）----
        r18 = dds().node("sub_node").domain(0).create()
        check("L8 建点 Succeeded/ok",
              r18.status == ResStatus.Succeeded and r18.msg == "ok", str(r18))
        sub_node = handler._nodes.get("sub_node")

        got = []
        r19 = dds().node("sub_node").topic("sub_t").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.RELIABLE)).sub_cb(
            lambda d: got.append(d.data())).create_sub()
        check("L8 builder 链注册 Succeeded/ok",
              r19.status == ResStatus.Succeeded and r19.msg == "ok", str(r19))
        info8 = sub_node._sub_topics.get("sub_t")
        check("L8 reader 登记表", info8 is not None
              and info8["reader"] is not None and info8["data"] is not None
              and info8["listener"] is not None,
              str(list(sub_node._sub_topics)))
        gq8 = info8["reader"].get_qos()
        check("L8 QoS 读回（reliability）",
              gq8.reliability().kind == fastdds.RELIABLE_RELIABILITY_QOS,
              str(gq8.reliability().kind))

        # 同进程独立发布方注入 3 条（域 0 默认发现互通）
        factory = fastdds.DomainParticipantFactory.get_instance()
        pp = factory.create_participant(0, fastdds.DomainParticipantQos())
        pts = fastdds.TypeSupport(YomkDdsStd.MStringPubSubType())
        pp.register_type(pts)
        pt = pp.create_topic("sub_t", YomkDdsStd.MStringPubSubType().get_name(),
                             fastdds.TopicQos())
        pw = pp.create_publisher(fastdds.PublisherQos()).create_datawriter(
            pt, fastdds.DataWriterQos())
        try:
            import time
            time.sleep(1.0)   # 等发现匹配
            for s in ("m0", "m1", "m2"):
                m = YomkDdsStd.MString()
                m.data(s)
                pw.write(m)
            deadline = time.time() + 5.0
            while len(got) < 3 and time.time() < deadline:
                time.sleep(0.1)
        finally:
            pp.delete_contained_entities()
            factory.delete_participant(pp)
        check("L8 回调逐条收到", got == ["m0", "m1", "m2"], str(got))

        r20 = dds().node("sub_node").topic("sub_t").type(
            YomkDdsStd.MStringPubSubType()).sub_cb(
            lambda d: None).create_sub()
        check("L8 主题重名逐字", r20.status == ResStatus.Failed
              and r20.msg == "createSubTopic [sub_t] failed on node [sub_node]",
              repr(r20.msg))
        r21 = dds().node("sub_node").topic("sub_x").create_sub()
        check("L8 未累积 callback Invalid 逐字", r21.status == ResStatus.Invalid
              and r21.msg == "sub_cb() callback is required", repr(r21.msg))
        r22 = dds().node("sub_node").topic("sub_y").sub_cb(
            lambda d: None).create_sub()
        check("L8 未累积 type 逐字", r22.status == ResStatus.Failed
              and r22.msg == "createSubTopic [sub_y] failed on node [sub_node]",
              repr(r22.msg))

        r23 = dds().node("sub_node").remove()
        check("L8 删除节点 Succeeded/ok",
              r23.status == ResStatus.Succeeded and r23.msg == "ok", str(r23))
        check("L8 teardown 清登记表",
              sub_node._sub_topics == {} and sub_node._topics == {}
              and sub_node.participant_ is None,
              f"{sub_node._sub_topics}, {sub_node._topics}, "
              f"{sub_node.participant_}")

        # ---- L9：消息发布（真 DDS，端到端收发）----
        r24 = dds().node("pub2_node").domain(0).create()
        check("L9 建点 Succeeded/ok",
              r24.status == ResStatus.Succeeded and r24.msg == "ok", str(r24))
        r25 = dds().node("pub2_node").topic("pub_t").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("L9 注册发布主题 Succeeded/ok",
              r25.status == ResStatus.Succeeded and r25.msg == "ok", str(r25))

        # 同进程独立订阅方接收（域 0 默认发现互通）
        got9 = []
        factory = fastdds.DomainParticipantFactory.get_instance()
        sp = factory.create_participant(0, fastdds.DomainParticipantQos())
        spts = fastdds.TypeSupport(YomkDdsStd.MStringPubSubType())
        sp.register_type(spts)
        st = sp.create_topic("pub_t", YomkDdsStd.MStringPubSubType().get_name(),
                             fastdds.TopicQos())

        class SubListener9(fastdds.DataReaderListener):
            def __init__(self, buf, cb):
                super().__init__()
                self._buf = buf
                self._cb = cb

            def on_data_available(self, reader):
                info = fastdds.SampleInfo()
                while fastdds.RETCODE_OK == reader.take_next_sample(
                        self._buf, info):
                    if (info.valid_data
                            and info.instance_state
                            == fastdds.ALIVE_INSTANCE_STATE):
                        self._cb(self._buf)

        sbuf = YomkDdsStd.MString()
        sl = SubListener9(sbuf, lambda d: got9.append(d.data()))
        sr = sp.create_subscriber(fastdds.SubscriberQos()).create_datareader(
            st, fastdds.DataReaderQos(), sl)
        try:
            import time
            time.sleep(1.0)   # 等发现匹配
            send_ok = True
            for s in ("n0", "n1", "n2"):
                m = YomkDdsStd.MString()
                m.data(s)
                rp = dds().node("pub2_node").topic("pub_t").data(m).publish()
                if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                    send_ok = False
            check("L9 逐条发布 Succeeded/ok", send_ok, str(rp))
            # 借用语义：同步写入，write 返回后 caller 引用仍可读写
            m_b = YomkDdsStd.MString()
            m_b.data("borrow")
            rp = dds().node("pub2_node").topic("pub_t").data(m_b).publish()
            check("L9 借用条发布 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            check("L9 借用语义（write 后 caller 引用仍可读写）",
                  m_b.data() == "borrow", repr(m_b.data()))
            deadline = time.time() + 5.0
            while len(got9) < 4 and time.time() < deadline:
                time.sleep(0.1)
        finally:
            sp.delete_contained_entities()
            factory.delete_participant(sp)
        check("L9 端到端逐条收到", got9 == ["n0", "n1", "n2", "borrow"],
              str(got9))

        rp = dds().node("pub2_node").topic("pub_x").data(
            YomkDdsStd.MString()).publish()
        check("L9 未注册主题逐字", rp.status == ResStatus.Failed
              and rp.msg == "publish [pub_x] failed on node [pub2_node]",
              repr(rp.msg))
        rp = dds().node("pub2_node").topic("pub_t").publish()
        check("L9 data 未累积逐字", rp.status == ResStatus.Failed
              and rp.msg == "publish [pub_t] failed on node [pub2_node]",
              repr(rp.msg))
        rp = dds().node("pub2_node").remove()
        check("L9 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("pub2_node").topic("pub_t").data(
            YomkDdsStd.MString()).publish()
        check("L9 删除后未知名逐字", rp.status == ResStatus.Failed
              and rp.msg == "node [pub2_node] not exists", repr(rp.msg))

        # ---- L10：缓冲借出（真 DDS；绑定缺借出通道 → 判空回退普通发布）----
        r31 = dds().node("loan_node").domain(0).create()
        check("L10 建点 Succeeded/ok",
              r31.status == ResStatus.Succeeded and r31.msg == "ok", str(r31))
        r32 = dds().node("loan_node").topic("loan_t").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("L10 注册发布主题 Succeeded/ok",
              r32.status == ResStatus.Succeeded and r32.msg == "ok", str(r32))

        # plain 类型主题借出：绑定缺借出通道（loan_sample 的 void*& 出参
        # 无可写引用类型、discard_loan 未暴露）——恒 None，业务判空回退
        s = dds().node("loan_node").topic("loan_t").loan()
        check("L10 借出判空（绑定缺通道恒 None）", s is None, repr(s))

        # 判空回退分支：data(d).publish() 端到端（MInt32 plain 类型）
        got10 = []
        factory = fastdds.DomainParticipantFactory.get_instance()
        sp = factory.create_participant(0, fastdds.DomainParticipantQos())
        spts = fastdds.TypeSupport(YomkDdsStd.MInt32PubSubType())
        sp.register_type(spts)
        st = sp.create_topic("loan_t", YomkDdsStd.MInt32PubSubType().get_name(),
                             fastdds.TopicQos())

        class IntListener(fastdds.DataReaderListener):
            def __init__(self, buf, cb):
                super().__init__()
                self._buf = buf
                self._cb = cb

            def on_data_available(self, reader):
                info = fastdds.SampleInfo()
                while fastdds.RETCODE_OK == reader.take_next_sample(
                        self._buf, info):
                    if (info.valid_data
                            and info.instance_state
                            == fastdds.ALIVE_INSTANCE_STATE):
                        self._cb(self._buf)

        ibuf = YomkDdsStd.MInt32()
        il = IntListener(ibuf, lambda d: got10.append(d.data()))
        ir = sp.create_subscriber(fastdds.SubscriberQos()).create_datareader(
            st, fastdds.DataReaderQos(), il)
        try:
            import time
            time.sleep(1.0)   # 等发现匹配
            send_ok = True
            for v in (1, 2, 3):
                m = YomkDdsStd.MInt32()
                m.data(v)
                rp = dds().node("loan_node").topic("loan_t").data(m).publish()
                if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                    send_ok = False
            check("L10 回退路径逐条发布 Succeeded/ok", send_ok, str(rp))
            deadline = time.time() + 5.0
            while len(got10) < 3 and time.time() < deadline:
                time.sleep(0.1)
        finally:
            sp.delete_contained_entities()
            factory.delete_participant(sp)
        check("L10 回退路径端到端逐条收到", got10 == [1, 2, 3], str(got10))

        rp = dds().node("loan_node").topic("loan_x").loan()
        check("L10 未注册主题借出 None", rp is None, repr(rp))
        rp = dds().node("loan_node").remove()
        check("L10 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("loan_node").topic("loan_t").loan()
        check("L10 删除后借出 None", rp is None, repr(rp))

        # ---- L11：缓冲归还（真 DDS；绑定缺归还通道 → 恒失败逐字回显）----
        r41 = dds().node("rl_node").domain(0).create()
        check("L11 建点 Succeeded/ok",
              r41.status == ResStatus.Succeeded and r41.msg == "ok", str(r41))
        r42 = dds().node("rl_node").topic("rl_t").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("L11 注册发布主题 Succeeded/ok",
              r42.status == ResStatus.Succeeded and r42.msg == "ok", str(r42))

        # 借出前置事实：绑定缺借出通道恒 None——业务无样本可归还，
        # 判空分支即可覆盖归还路径
        s11 = dds().node("rl_node").topic("rl_t").loan()
        check("L11 借出判空（无样本可归还）", s11 is None, repr(s11))

        # 归还（样本占位形态）：绑定缺归还通道（discard_loan 未暴露）恒失败
        rp = dds().node("rl_node").topic("rl_t").sample(
            object()).return_loan()
        check("L11 归还失败逐字（绑定缺归还通道）",
              rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [rl_t] failed on node [rl_node]",
              repr(rp.msg))
        # 归还（未累积 sample）：无 builder 侧拦截，节点层失败逐字回显
        rp = dds().node("rl_node").topic("rl_t").return_loan()
        check("L11 sample 未累积逐字", rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [rl_t] failed on node [rl_node]",
              repr(rp.msg))
        rp = dds().node("rl_node").topic("rl_x").sample(
            object()).return_loan()
        check("L11 未注册主题逐字", rp.status == ResStatus.Failed
              and rp.msg == "returnLoan [rl_x] failed on node [rl_node]",
              repr(rp.msg))
        rp = dds().node("rl_node").remove()
        check("L11 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("rl_node").topic("rl_t").sample(
            object()).return_loan()
        check("L11 删除后未知名逐字", rp.status == ResStatus.Failed
              and rp.msg == "node [rl_node] not exists", repr(rp.msg))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n节点生命周期测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
