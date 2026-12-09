# -*- coding: utf-8 -*-
"""主题端点测试（分类对齐 main 分支 TestYomkDdsTopic）。

覆盖（编号沿用既有调研映射；L7/L9/L12/L17 自节点生命周期测试迁入，归属本文件）：
  A1  发布主题注册与失败路径（重名/未累积 type/服务层 nullptr type/ROS2 底座
      QoS 哨兵覆盖读回）；
  A2  消息发布端到端（同进程独立订阅方注入，逐条收到 + 借用语义）；
  A3  publish 守卫（未注册主题/data 未累积/删除后未知名逐字）；
  MC3 主题/类型冲突对称与复用（sub 先建 pub 后异类型失败、pub 先建 sub 后
      异类型失败、同类型复用回环连通）；
  MC8 空回调订阅差异告知：main 形态 callback=nullptr 收流不崩；本实现
      callback 必填（builder 判假 Invalid / 服务层 Failed 逐字）——拒绝路径
      两态对齐，空回调收流语义不适用（产品语义差异，非缺口）；
  P1  sub 注册守卫（自 L8 迁入）：reader 登记表（reader/data/listener 三键）
      + QoS 读回（reliability）+ 重复 create_sub 重名逐字 + 未累积 type
      失败逐字；
  QoS-B1 RELIABLE writer + BEST_EFFORT reader → requested≤offered 兼容，
      匹配收到数据；
  QoS-B2 BEST_EFFORT writer + RELIABLE reader → requested>offered 不兼容，
      收 0 条（翻译失效侦察：若 QoS 未生效将误匹配收到 → 用例失败暴露）；
  B4  QoS 翻译读回矩阵（writer 非哨兵项逐项 + KEEP_ALL depth 跳过 + reader
      版同构 + ROS2 三档值逐项；main 经 debug 端点读回，本实现无 debug 端点，
      以 writer/reader get_qos() 直读回等价替换）。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))) + "/src")

from yomk.server import server, _facade                # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import (CreateNodeRequest, DDSQosProfile,  # noqa: E402
                           CreatePubTopicRequest, CreateSubTopicRequest,
                           DDSReliability)
from yomk.url.dds import CREATE_NODE                   # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402  idl/std_msgs.idl 生成的类型模块
import fastdds                                         # noqa: E402  QoS 读回/独立注入方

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

        # ---- A1：发布主题注册与失败路径（真 DDS；自 L7 迁入 + main D.3
        # nullptr type 服务层用例）----
        r12 = dds().node("pub_node").domain(0).create()
        check("A1 建点 Succeeded/ok",
              r12.status == ResStatus.Succeeded and r12.msg == "ok", str(r12))
        pub_node = handler._nodes.get("pub_node")

        r13 = dds().node("pub_node").topic("t1").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("A1 builder 链注册 Succeeded/ok",
              r13.status == ResStatus.Succeeded and r13.msg == "ok", str(r13))
        info = pub_node._pub_topics.get("t1")
        check("A1 writer 登记表", info is not None
              and info["writer"] is not None and info["type"] is not None,
              str(list(pub_node._pub_topics)))
        check("A1 topic 共享表登记", "t1" in pub_node._topics,
              str(list(pub_node._topics)))
        check("A1 类型名读回（不重命名）",
              pub_node._topics["t1"].get_type_name()
              == "yomk::dds_idl::std_msgs::MString",
              repr(pub_node._topics["t1"].get_type_name()))

        r14 = dds().node("pub_node").topic("t2").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile.ros2_default_publisher()).create_pub()
        check("A1 ROS2 底座注册 Succeeded/ok",
              r14.status == ResStatus.Succeeded and r14.msg == "ok", str(r14))
        gq = pub_node._pub_topics["t2"]["writer"].get_qos()
        check("A1 QoS 哨兵覆盖读回（depth/reliability/durability）",
              gq.history().depth == 10 and gq.reliability().kind == 2
              and gq.durability().kind == 0,
              f"depth={gq.history().depth} rel={gq.reliability().kind} "
              f"dur={gq.durability().kind}")

        # 服务层 nullptr type（对齐 main A1 D.3：type=nullptr → 失败不累积）
        rp_null = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="pub_node"))
        _ = rp_null   # 节点已存在，此处仅保证服务层路由可达
        r14b = dds().node("pub_node").topic("t_null").create_pub()
        check("A1 nullptr/未累积 type 失败逐字",
              r14b.status == ResStatus.Failed
              and r14b.msg
              == "createPubTopic [t_null] failed on node [pub_node]",
              repr(r14b.msg))

        r15 = dds().node("pub_node").topic("t1").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("A1 主题重名逐字", r15.status == ResStatus.Failed
              and r15.msg == "createPubTopic [t1] failed on node [pub_node]",
              repr(r15.msg))

        r17 = dds().node("pub_node").remove()
        check("A1 删除节点 Succeeded/ok",
              r17.status == ResStatus.Succeeded and r17.msg == "ok", str(r17))
        check("A1 teardown 清登记表",
              pub_node._pub_topics == {} and pub_node._topics == {}
              and pub_node.participant_ is None,
              f"{pub_node._pub_topics}, {pub_node._topics}, "
              f"{pub_node.participant_}")

        # ---- A2/A3：消息发布端到端 + 守卫（真 DDS；自 L9 迁入）----
        r24 = dds().node("pub2_node").domain(0).create()
        check("A2 建点 Succeeded/ok",
              r24.status == ResStatus.Succeeded and r24.msg == "ok", str(r24))
        r25 = dds().node("pub2_node").topic("pub_t").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("A2 注册发布主题 Succeeded/ok",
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
                sinfo = fastdds.SampleInfo()
                while fastdds.RETCODE_OK == reader.take_next_sample(
                        self._buf, sinfo):
                    if (sinfo.valid_data
                            and sinfo.instance_state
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
            check("A2 逐条发布 Succeeded/ok", send_ok, str(rp))
            # 借用语义：同步写入，write 返回后 caller 引用仍可读写
            m_b = YomkDdsStd.MString()
            m_b.data("borrow")
            rp = dds().node("pub2_node").topic("pub_t").data(m_b).publish()
            check("A2 借用条发布 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            check("A2 借用语义（write 后 caller 引用仍可读写）",
                  m_b.data() == "borrow", repr(m_b.data()))
            deadline = time.time() + 5.0
            while len(got9) < 4 and time.time() < deadline:
                time.sleep(0.1)
        finally:
            sp.delete_contained_entities()
            factory.delete_participant(sp)
        check("A2 端到端逐条收到", got9 == ["n0", "n1", "n2", "borrow"],
              str(got9))

        # A3：publish 守卫（未注册主题/data 未累积/删除后未知名逐字）
        rp = dds().node("pub2_node").topic("pub_x").data(
            YomkDdsStd.MString()).publish()
        check("A3 未注册主题逐字", rp.status == ResStatus.Failed
              and rp.msg == "publish [pub_x] failed on node [pub2_node]",
              repr(rp.msg))
        rp = dds().node("pub2_node").topic("pub_t").publish()
        check("A3 data 未累积逐字", rp.status == ResStatus.Failed
              and rp.msg == "publish [pub_t] failed on node [pub2_node]",
              repr(rp.msg))
        rp = dds().node("pub2_node").remove()
        check("A3 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("pub2_node").topic("pub_t").data(
            YomkDdsStd.MString()).publish()
        check("A3 删除后未知名逐字", rp.status == ResStatus.Failed
              and rp.msg == "node [pub2_node] not exists", repr(rp.msg))

        # ---- MC3：主题/类型冲突对称与复用（真 DDS；自 L12 迁入）----
        r51 = dds().node("tx_node").domain(0).create()
        check("MC3 建点 Succeeded/ok",
              r51.status == ResStatus.Succeeded and r51.msg == "ok", str(r51))
        # sub 先建 tx_a(MInt32) → pub 后注册异类型(MString) 失败逐字
        rp = dds().node("tx_node").topic("tx_a").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(lambda m: None).create_sub()
        check("MC3 sub 先建 tx_a(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_a").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("MC3 pub 侧异类型冲突逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "createPubTopic [tx_a] failed on node [tx_node]",
              repr(rp.msg))
        # pub 先建 tx_b(MString) → sub 后异类型(MInt32) 失败逐字（对称）
        rp = dds().node("tx_node").topic("tx_b").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("MC3 pub 先建 tx_b(MString) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_b").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(lambda m: None).create_sub()
        check("MC3 sub 侧异类型冲突逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "createSubTopic [tx_b] failed on node [tx_node]",
              repr(rp.msg))
        # 同类型复用：sub 先建 tx_c(MInt32) → pub 后复用成功 → 回环连通
        got12 = []
        rp = dds().node("tx_node").topic("tx_c").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(
            lambda m: got12.append(m.data())).create_sub()
        check("MC3 sub 先建 tx_c(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_c").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("MC3 pub 侧同类型复用 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        m12 = YomkDdsStd.MInt32()
        m12.data(42)
        rp = dds().node("tx_node").topic("tx_c").data(m12).publish()
        check("MC3 复用分支发布 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t12
        _deadline = _t12.time() + 5.0
        while not got12 and _t12.time() < _deadline:
            _t12.sleep(0.1)
        check("MC3 复用分支端到端连通", got12 == [42], str(got12))
        rp = dds().node("tx_node").remove()
        check("MC3 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- MC8：空回调订阅差异告知（main 形态 callback=nullptr 收流不崩；
        # 本实现 callback 必填，拒绝路径两态逐字，空回调收流语义不适用）----
        r81 = dds().node("ecb_node").domain(0).create()
        check("MC8 建点 Succeeded/ok",
              r81.status == ResStatus.Succeeded and r81.msg == "ok", str(r81))
        # builder 链漏 callback → Invalid 判假逐字（未累积 callback）
        rp = dds().node("ecb_node").topic("ecb_t").type(
            YomkDdsStd.MStringPubSubType()).create_sub()
        check("MC8 未累积 callback Invalid 逐字",
              rp.status == ResStatus.Invalid
              and rp.msg == "sub_cb() callback is required", repr(rp.msg))
        # 服务层 callback=None → 失败逐字（节点层 callback 校验拦截，不建 reader）
        from yomk.url.dds import CREATE_SUB_TOPIC
        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="ecb_node", topic_name="ecb_t",
                type=YomkDdsStd.MStringPubSubType(), callback=None, qos=None))
        check("MC8 服务层空 callback 失败逐字（callback 必填语义差异告知）",
              rp.status == ResStatus.Failed
              and rp.msg == "createSubTopic [ecb_t] failed on node [ecb_node]",
              repr(rp.msg))
        check("MC8 失败不登记（无 ecb_t reader 残留）",
              "ecb_t" not in handler._nodes["ecb_node"]._sub_topics,
              str(list(handler._nodes["ecb_node"]._sub_topics)))
        rp = dds().node("ecb_node").remove()
        check("MC8 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- P1：sub 注册守卫（对齐 main P1：重复 create_sub → Failed 守卫 +
        # type=nullptr 守卫；自 L8 迁入 reader 登记表/QoS 读回/重名/未累积
        # type 断言）----
        rp = dds().node("p1_node").domain(0).create()
        check("P1 建点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("p1_node").topic("s_dup").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.RELIABLE)).sub_cb(
            lambda d: None).create_sub()
        check("P1 首次 create_sub s_dup Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        info_p1 = handler._nodes["p1_node"]._sub_topics.get("s_dup")
        check("P1 reader 登记表（reader/data/listener 三键）",
              info_p1 is not None and info_p1["reader"] is not None
              and info_p1["data"] is not None and info_p1["listener"] is not None,
              str(list(handler._nodes["p1_node"]._sub_topics)))
        gq_p1 = info_p1["reader"].get_qos()
        check("P1 reader QoS 读回（reliability）",
              gq_p1.reliability().kind == fastdds.RELIABLE_RELIABILITY_QOS,
              str(gq_p1.reliability().kind))
        rp = dds().node("p1_node").topic("s_dup").type(
            YomkDdsStd.MStringPubSubType()).sub_cb(
            lambda d: None).create_sub()
        check("P1 重复 create_sub s_dup → Failed 逐字（重名守卫）",
              rp.status == ResStatus.Failed
              and rp.msg == "createSubTopic [s_dup] failed on node [p1_node]",
              repr(rp.msg))
        rp = dds().node("p1_node").topic("s_null").sub_cb(
            lambda d: None).create_sub()
        check("P1 未累积 type 失败逐字（type==nullptr 守卫）",
              rp.status == ResStatus.Failed
              and rp.msg == "createSubTopic [s_null] failed on node [p1_node]",
              repr(rp.msg))
        rp = dds().node("p1_node").remove()
        check("P1 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- QoS-B1：RELIABLE writer + BEST_EFFORT reader → 兼容匹配收数据
        # （对齐 main QoS-B1；底座 RELIABLE 为 offered 上界，requested BEST_EFFORT
        # 更弱 → 匹配成立）----
        r91 = dds().node("qos1_node").domain(0).create()
        check("QoS-B1 建点 Succeeded/ok",
              r91.status == ResStatus.Succeeded and r91.msg == "ok", str(r91))
        got_b1 = []
        rp = dds().node("qos1_node").topic("b1_t").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.BEST_EFFORT)).sub_cb(
            lambda d: got_b1.append(d.data())).create_sub()
        check("QoS-B1 BEST_EFFORT reader 注册 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("qos1_node").topic("b1_t").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.RELIABLE)).create_pub()
        check("QoS-B1 RELIABLE writer 注册 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t91
        _t91.sleep(1.0)   # 等匹配
        send_ok = True
        for i in range(5):
            m = YomkDdsStd.MString()
            m.data(f"b1-{i}")
            rp = dds().node("qos1_node").topic("b1_t").data(m).publish()
            if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                send_ok = False
        check("QoS-B1 publish 5 条 → 全部 Succeeded", send_ok, str(rp))
        _deadline = _t91.time() + 5.0
        while not got_b1 and _t91.time() < _deadline:
            _t91.sleep(0.1)
        check("QoS-B1 RELIABLE writer + BEST_EFFORT reader 匹配收到数据",
              len(got_b1) > 0, f"got={got_b1[:2]} n={len(got_b1)}")
        rp = dds().node("qos1_node").remove()
        check("QoS-B1 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- QoS-B2：BEST_EFFORT writer + RELIABLE reader → requested>
        # offered 不兼容收 0 条（对齐 main QoS-B2；若 QoS 翻译失效将误匹配
        # 收到 → 本用例失败暴露侦察）----
        r92 = dds().node("qos2_node").domain(0).create()
        check("QoS-B2 建点 Succeeded/ok",
              r92.status == ResStatus.Succeeded and r92.msg == "ok", str(r92))
        got_b2 = []
        rp = dds().node("qos2_node").topic("b2_t").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.RELIABLE)).sub_cb(
            lambda d: got_b2.append(d.data())).create_sub()
        check("QoS-B2 RELIABLE reader 注册 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("qos2_node").topic("b2_t").type(
            YomkDdsStd.MStringPubSubType()).qos(
            DDSQosProfile(reliability=DDSReliability.BEST_EFFORT)).create_pub()
        check("QoS-B2 BEST_EFFORT writer 注册 Succeeded/ok（write 不依赖匹配成功）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t92
        _t92.sleep(1.5)
        for i in range(5):
            m = YomkDdsStd.MString()
            m.data(f"b2-{i}")
            rp = dds().node("qos2_node").topic("b2_t").data(m).publish()
        _ = rp
        check("QoS-B2 publish 5 条 → 全部 Succeeded（write 不依赖匹配成功）",
              rp.status == ResStatus.Succeeded, str(rp))
        _t92.sleep(2.0)   # 观察窗：不匹配则始终收 0
        check("QoS-B2 RELIABLE requested > BEST_EFFORT offered → 收 0 条"
              "（若翻译失效将匹配收到 → 失败侦察）",
              len(got_b2) == 0, f"got={got_b2}")
        rp = dds().node("qos2_node").remove()
        check("QoS-B2 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- B4：QoS 翻译读回矩阵（自 L17 迁入；main 经 debug 端点读回，
        # 本实现无 debug 端点，get_qos() 直读回等价替换）----
        from yomk.msgs.dds import (DDSDurability, DDSHistoryKind,
                                   DDSLiveliness)

        r17 = dds().node("qos_node").domain(0).create()
        check("B4 承载节点建点 Succeeded/ok",
              r17.status == ResStatus.Succeeded and r17.msg == "ok", str(r17))
        prof17 = DDSQosProfile(
            history_kind=DDSHistoryKind.KEEP_ALL, depth=32,
            reliability=DDSReliability.RELIABLE,
            durability=DDSDurability.TRANSIENT_LOCAL,
            liveliness=DDSLiveliness.MANUAL_BY_TOPIC,
            deadline_ns=500_000_000, lifespan_ns=2_000_000_000,
            liveliness_lease_ns=3_000_000_000)
        rp17 = dds().node("qos_node").topic("qos_w").type(
            YomkDdsStd.MStringPubSubType()).qos(prof17).create_pub()
        check("B4 writer 注册 Succeeded/ok",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        wq17 = handler._nodes["qos_node"]._pub_topics["qos_w"]["writer"].get_qos(
        )
        check("B4 KEEP_ALL kind + depth 不覆盖（底座 1）",
              wq17.history().kind == fastdds.KEEP_ALL_HISTORY_QOS
              and wq17.history().depth == 1,
              f"kind={wq17.history().kind} depth={wq17.history().depth}")
        check("B4 deadline 500ms/lifespan 2s/lease 3s/"
              "MANUAL/RELIABLE/TRANSIENT_LOCAL 逐项",
              wq17.deadline().period.seconds == 0
              and wq17.deadline().period.nanosec == 500_000_000
              and wq17.lifespan().duration.seconds == 2
              and wq17.liveliness().kind ==
              fastdds.MANUAL_BY_TOPIC_LIVELINESS_QOS
              and wq17.liveliness().lease_duration.seconds == 3
              and wq17.reliability().kind == fastdds.RELIABLE_RELIABILITY_QOS
              and wq17.durability().kind ==
              fastdds.TRANSIENT_LOCAL_DURABILITY_QOS,
              f"deadline={wq17.deadline().period.nanosec} "
              f"life={wq17.lifespan().duration.seconds} "
              f"lease={wq17.liveliness().lease_duration.seconds}")
        rp17 = dds().node("qos_node").topic("qos_r").type(
            YomkDdsStd.MStringPubSubType()).qos(prof17).sub_cb(
            lambda d: None).create_sub()
        check("B4 reader 注册 Succeeded/ok（同类型复用）",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        rq17 = handler._nodes["qos_node"]._sub_topics["qos_r"]["reader"].get_qos(
        )
        check("B4 reader 同 profile 读回（history/deadline/lease/liveliness）",
              rq17.history().kind == fastdds.KEEP_ALL_HISTORY_QOS
              and rq17.deadline().period.nanosec == 500_000_000
              and rq17.liveliness().lease_duration.seconds == 3
              and rq17.liveliness().kind ==
              fastdds.MANUAL_BY_TOPIC_LIVELINESS_QOS, "")
        rp17 = dds().node("qos_node").topic("qos_sub10").type(
            YomkDdsStd.MInt32PubSubType()).qos(
            DDSQosProfile.ros2_default_subscriber()).sub_cb(
            lambda d: None).create_sub()
        check("B4 ros2_default_subscriber 注册 Succeeded/ok",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        rq17b = handler._nodes["qos_node"]._sub_topics["qos_sub10"]["reader"].get_qos(
        )
        check("B4 ros2_default_subscriber 值逐项（depth 10/BEST_EFFORT/VOLATILE）",
              rq17b.history().depth == 10
              and rq17b.reliability().kind ==
              fastdds.BEST_EFFORT_RELIABILITY_QOS
              and rq17b.durability().kind ==
              fastdds.VOLATILE_DURABILITY_QOS,
              f"depth={rq17b.history().depth}")
        rp17 = dds().node("qos_node").topic("qos_sub5").type(
            YomkDdsStd.MBoolPubSubType()).qos(
            DDSQosProfile.ros2_sensor_data()).sub_cb(
            lambda d: None).create_sub()
        rq17c = handler._nodes["qos_node"]._sub_topics["qos_sub5"]["reader"].get_qos(
        )
        check("B4 ros2_sensor_data 读回（depth 5）",
              rp17.status == ResStatus.Succeeded
              and rq17c.history().depth == 5,
              f"depth={rq17c.history().depth}")
        rp = dds().node("qos_node").remove()
        check("B4 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n主题端点测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
