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
      可归还）、删除节点后未知名逐字；
  L12 主题/类型冲突对称与复用（对齐 main Topic MC3 T9 + Types MC5 A1/A2）：
      sub 先建 pub 后异类型失败逐字（pub 侧）、pub 先建 sub 后异类型失败
      逐字（sub 侧对称）、同类型复用成功且端到端连通；
  L13 多类型边界 payload 端到端（对齐 main Types MC5 Part B 六代表类型）：
      MFloat32/MFloat64（NaN/±Inf/极值）、MInt64（极值）、MBool、
      MString（空/UTF-8/emoji/超长）、MByteArray（空/边界字节）→
      同节点本地回环透传无损坏；
  L14 load_cfg 前后时序与非法直配容错（对齐 main HandlerLifecycle A/F/H）：
      load 前建点成功、load 合法后建点成功（合成链不阻断）、非法直配串
      建点失败逐字且不登记、apply_discovery_servers 白盒（非法串早退
      不改 qos/合法串置 CLIENT 模式）；
  L15 XML profiles 三级提取链（对齐 main NodeLifecycle C-3 + HandlerLifecycle
      F/G）：白盒按名命中/默认档兑底/全落空重置 DEFAULT/空串直返、load_cfg
      端到端同名 profile 生效（leaseDuration 读回 + 节点名不被 XML 顶掉）、
      重复 load 缓存整体替换（旧档消失新档生效）；
  L20 DS spawn 连通性（对齐 main NodeLifecycle Part F）：spawn 仓库内 fastdds
      CLI server（argv 同构）+ A/B 双节点 CLIENT 直配异域（201/202）互通收发
      （200ms 持续发布 + 6s 超时窗 ≥1 条）→ 进程组杀无孤儿残留；
  L21 env 直配 spawn 端到端（对齐 main Part G）：spawn server 非缺省端口
      11812（哨兵）+ setenv 开关与 UDP 串 + 请求不带 locator（缺省构造读 env）
      + 两节点异域（203/204）互通收发 → unsetenv 收尾 + 进程组杀；
  L16 TCP 直配白盒（对齐 main NodeLifecycle C-2b）：TCP 串解析单项、
      TCPv4 locator 照推（kind/port/address 读回）、UDP+TCP 双通道叠加
      并存按序（传输描述符注入绑定缺通道不适用，差异告知见 helper 文件头）；
  L17 QoS 翻译读回矩阵：writer 非哨兵项逐项（KEEP_ALL + depth 跳过/deadline/
      lifespan/lease/liveliness/reliability/durability）、reader 版同构、
      ROS2 三档（subscriber/sensor_data）值逐项；
  L18 同域双节点共存（对齐 main NodeLifecycle node_a/node_b）+ 节点层
      二道防御（绕过 handler 查重直调 set_domain_id 第二次逐字拒绝）；
  L19 类型全集补全（超越 main 六代表）：余下 10 个标量（MByte/MChar/
      MInt8/MInt16/MInt32/MUInt8/MUInt16/MUInt32/MUInt64/MUChar）边界
      payload 端到端 + Array 族代表（MFloat32Array/MInt16Array 固定数组
      data(list) 整体写入）；Seq 与 MultiArray 的 data 为 loanable
      sequence，绑定缺写入通道（length 赋值不分配 buffer、下标写触发
      底层 out_of_range 直接 abort 进程），不做端到端，差异告知与
      loan 缺通道同口径。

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
from yomk.msgs import String                           # noqa: E402  delete_node 载荷
from yomk.msgs.dds import (CreateNodeRequest, DDSQosProfile,  # noqa: E402
                           CreatePubTopicRequest, CreateSubTopicRequest,
                           PublishRequest, DDSReliability)
from yomk.url.dds import (CREATE_NODE, CREATE_PUB_TOPIC,  # noqa: E402
                          CREATE_SUB_TOPIC, PUBLISH, DELETE_NODE)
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

        # ---- L12：主题/类型冲突对称与复用（真 DDS；对齐 main Topic MC3 T9
        # + Types MC5 A1/A2）----
        r51 = dds().node("tx_node").domain(0).create()
        check("L12 建点 Succeeded/ok",
              r51.status == ResStatus.Succeeded and r51.msg == "ok", str(r51))
        # sub 先建 tx_a(MInt32) → pub 后注册异类型(MString) 失败逐字
        rp = dds().node("tx_node").topic("tx_a").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(lambda m: None).create_sub()
        check("L12 sub 先建 tx_a(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_a").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("L12 pub 侧异类型冲突逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "createPubTopic [tx_a] failed on node [tx_node]",
              repr(rp.msg))
        # pub 先建 tx_b(MString) → sub 后异类型(MInt32) 失败逐字（对称）
        rp = dds().node("tx_node").topic("tx_b").type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("L12 pub 先建 tx_b(MString) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_b").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(lambda m: None).create_sub()
        check("L12 sub 侧异类型冲突逐字",
              rp.status == ResStatus.Failed
              and rp.msg == "createSubTopic [tx_b] failed on node [tx_node]",
              repr(rp.msg))
        # 同类型复用：sub 先建 tx_c(MInt32) → pub 后复用成功 → 回环连通
        got12 = []
        rp = dds().node("tx_node").topic("tx_c").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(
            lambda m: got12.append(m.data())).create_sub()
        check("L12 sub 先建 tx_c(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tx_node").topic("tx_c").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("L12 pub 侧同类型复用 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        m12 = YomkDdsStd.MInt32()
        m12.data(42)
        rp = dds().node("tx_node").topic("tx_c").data(m12).publish()
        check("L12 复用分支发布 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t12
        _deadline = _t12.time() + 5.0
        while not got12 and _t12.time() < _deadline:
            _t12.sleep(0.1)
        check("L12 复用分支端到端连通", got12 == [42], str(got12))
        rp = dds().node("tx_node").remove()
        check("L12 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- L13：多类型边界 payload 端到端（真 DDS；对齐 main Types MC5
        # Part B 六代表类型，同节点本地回环透传无损坏）----
        import math as _math

        def _fmatch(a, b, tol):
            # 浮点匹配：NaN↔NaN、±Inf 直比、有限值 isclose（float32 写入
            # 回读经 32 位舍入，须容差比较）
            if isinstance(a, float) and isinstance(b, float):
                if _math.isnan(a) and _math.isnan(b):
                    return True
                if _math.isinf(a) or _math.isinf(b):
                    return a == b
                return _math.isclose(a, b, rel_tol=tol)
            return a == b

        r61 = dds().node("tp_node").domain(0).create()
        check("L13 建点 Succeeded/ok",
              r61.status == ResStatus.Succeeded and r61.msg == "ok", str(r61))
        cases13 = [
            ("MFloat32", [float("nan"), float("inf"), float("-inf"),
                          3.4e38, -3.4e38, 0.0], 1e-5),
            ("MFloat64", [float("nan"), float("inf"), float("-inf"),
                          1.7e308, -1.7e308, 0.0], 1e-9),
            ("MInt64", [2 ** 63 - 1, -(2 ** 63), 0], None),
            ("MBool", [True, False], None),
            ("MString", ["", "中文utf8", "emoji🚀", "x" * 300], None),
            ("MByteArray", [b"", bytes([0, 1, 255, 128]),
                            bytes(range(256))], None),
        ]
        got13 = {name: [] for name, _, _ in cases13}

        def _to_cmp(name, v):
            # MByteArray 读回为 uint8_t_vector（SWIG proxy），统一转 bytes 比较
            return bytes(v) if name == "MByteArray" else v

        for name, values, _tol in cases13:
            tps = getattr(YomkDdsStd, name + "PubSubType")()
            rp = dds().node("tp_node").topic("tp_" + name).type(tps).sub_cb(
                lambda m, n=name: got13[n].append(
                    _to_cmp(n, m.data()))).create_sub()
            check(f"L13 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok",
                  str(rp))
            rp = dds().node("tp_node").topic("tp_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"L13 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok",
                  str(rp))
        import time as _t13
        _t13.sleep(1.0)   # 六 topic 一次性等发现匹配
        send_ok = True
        for name, values, _tol in cases13:
            for v in values:
                m = getattr(YomkDdsStd, name)()
                m.data(v)
                rp = dds().node("tp_node").topic(
                    "tp_" + name).data(m).publish()
                if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                    send_ok = False
        check("L13 六类型逐条发布 Succeeded/ok", send_ok, str(rp))
        _deadline = _t13.time() + 5.0
        expect_total = sum(len(vs) for _, vs, _ in cases13)
        while (sum(len(g) for g in got13.values()) < expect_total
               and _t13.time() < _deadline):
            _t13.sleep(0.1)
        for name, values, tol in cases13:
            recv = got13[name]
            sent = [_to_cmp(name, v) for v in values]
            if name.startswith("MFloat"):
                ok = len(recv) == len(values) and all(
                    any(_fmatch(r, s, tol) for s in sent) for r in recv)
            else:
                ok = len(recv) == len(values) and all(r in sent for r in recv)
            check(f"L13 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv}" if not ok else "")

        # ---- L14：load_cfg 前后时序与非法直配容错（真 DDS；对齐 main
        # HandlerLifecycle A/F/H）----
        # A：load 前建点成功（时序零依赖）
        r71 = dds().node("lc_node_a").domain(0).create()
        check("L14a load 前建点 Succeeded/ok",
              r71.status == ResStatus.Succeeded and r71.msg == "ok", str(r71))
        rp = dds().node("lc_node_a").remove()
        check("L14a 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # F：load_cfg 合法后建点成功（合成链不阻断；本实现 XML 提取链未接线
        # ——load 仅证明可解析并缓存，建点不受影响）
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            good = os.path.join(tmpdir, "good.xml")
            raw = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                   '<dds xmlns="http://www.eprosima.com/XMLSchemas/'
                   'fastRTPS_Profiles">\n'
                   '  <profiles>\n'
                   '    <participant profile_name="lc_test_profile"'
                   ' is_default_profile="false">\n'
                   '      <rtps><name>lc_test_node</name></rtps>\n'
                   '    </participant>\n'
                   '  </profiles>\n'
                   '</dds>\n')
            with open(good, "w") as f:
                f.write(raw)
            rp = dds().xml(good).load_cfg()
            check("L14b load_cfg 合法 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok",
                  str(rp))
        r72 = dds().node("lc_node_f").domain(0).create()
        check("L14c load 后建点 Succeeded/ok（合成链不阻断）",
              r72.status == ResStatus.Succeeded and r72.msg == "ok", str(r72))
        rp = dds().node("lc_node_f").remove()
        check("L14c 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # H：非法直配串建点失败逐字（经 /create_node 端点回显，不建 DDS 资源）
        rp = _facade.api_request(CREATE_NODE, CreateNodeRequest(
            node_name="lc_bad", domain_id=0,
            udp_discover_server_locator="1.2.3.4;"))
        check("L14d 非法直配串建点失败逐字（空项）",
              rp.status == ResStatus.Failed
              and rp.msg == "create node [lc_bad] failed: "
                            "empty server item in serverLocator [1.2.3.4;]",
              repr(rp.msg))
        rp = _facade.api_request(CREATE_NODE, CreateNodeRequest(
            node_name="lc_bad", domain_id=0,
            udp_discover_server_locator="1.2.3.4:abc"))
        check("L14e 非法直配串建点失败逐字（非法 port）",
              rp.status == ResStatus.Failed
              and rp.msg == "create node [lc_bad] failed: invalid port in "
                            "serverLocator item [1.2.3.4:abc]",
              repr(rp.msg))
        check("L14f 失败不登记节点",
              handler._nodes.get("lc_bad") is None,
              repr(list(handler._nodes)))
        # apply_discovery_servers 白盒：非法串早退不改 qos / 合法串置 CLIENT
        from yomk.dds.FastDDSXmlHelper import apply_discovery_servers
        qos14 = fastdds.DomainParticipantQos()
        err = apply_discovery_servers(qos14, "bad;", "")
        check("L14g apply 非法串早退逐字",
              err == "empty server item in serverLocator [bad;]", repr(err))
        check("L14h 失败不改 qos（发现协议保持默认 SIMPLE）",
              qos14.wire_protocol().builtin.discovery_config.discoveryProtocol
              == fastdds.DiscoveryProtocol_SIMPLE, "")
        err = apply_discovery_servers(qos14, "127.0.0.1:7400", "")
        check("L14i apply 合法串置 CLIENT 模式",
              err == ""
              and qos14.wire_protocol().builtin.discovery_config.
              discoveryProtocol == fastdds.DiscoveryProtocol_CLIENT
              and len(qos14.wire_protocol().builtin.discovery_config.
                      m_DiscoveryServers) == 1, repr(err))

        # ---- L15：XML profiles 三级提取链（白盒三态 + 端到端 + 重复 load
        # 整体替换；leaseDuration 为提取链最简可观察字段，对齐 main 惯例）----
        from yomk.dds.FastDDSXmlHelper import participant_qos_from_xml

        xml15 = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                 '<profiles xmlns="http://www.eprosima.com/XMLSchemas/'
                 'fastRTPS_Profiles">\n'
                 '    <participant profile_name="xml_by_name"'
                 ' is_default_profile="false">\n'
                 '        <rtps><builtin><discovery_config><leaseDuration>'
                 '<sec>123</sec></leaseDuration></discovery_config></builtin></rtps>\n'
                 '    </participant>\n'
                 '    <participant profile_name="xml_default"'
                 ' is_default_profile="true">\n'
                 '        <rtps><builtin><discovery_config><leaseDuration>'
                 '<sec>456</sec></leaseDuration></discovery_config></builtin></rtps>\n'
                 '    </participant>\n'
                 '</profiles>\n')
        qos15 = fastdds.DomainParticipantQos()
        got = participant_qos_from_xml(qos15, "xml_by_name", xml15)
        lease15 = got.wire_protocol().builtin.discovery_config.leaseDuration
        check("L15a 白盒按名 profile 命中（lease 123s、原对象注入）",
              lease15.seconds == 123 and got is qos15,
              f"lease={lease15.seconds}")
        got = participant_qos_from_xml(qos15, "no_such_node", xml15)
        check("L15b 白盒按名未命中默认档兑底（lease 456s）",
              got.wire_protocol().builtin.discovery_config.leaseDuration.
              seconds == 456,
              str(got.wire_protocol().builtin.discovery_config.
                  leaseDuration.seconds))
        got = participant_qos_from_xml(qos15, "xml_by_name", "<not-dds/>")
        check("L15c 白盒全落空重置 DEFAULT（lease 20s、新底座对象）",
              got is not qos15
              and got.wire_protocol().builtin.discovery_config.leaseDuration.
              seconds == 20,
              f"new={got is not qos15}")
        got = participant_qos_from_xml(qos15, "xml_by_name", "")
        check("L15d 白盒空串直返未触碰", got is qos15, "")

        # 端到端：load_cfg 缓存 raw 串 → 同名 profile 建点生效 + 节点名不被 XML 顶掉
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            f15 = os.path.join(tmpdir, "xml15.xml")
            with open(f15, "w") as fh:
                fh.write(xml15)
            rp = dds().xml(f15).load_cfg()
            check("L15e load_cfg Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            r15 = _facade.api_request(CREATE_NODE, CreateNodeRequest(
                node_name="xml_by_name", domain_id=0))
            check("L15e 同名 profile 建点 Succeeded/ok",
                  r15.status == ResStatus.Succeeded and r15.msg == "ok",
                  str(r15))
            nq15 = fastdds.DomainParticipantQos()
            handler._nodes["xml_by_name"].participant_.get_qos(nq15)
            lease15 = nq15.wire_protocol().builtin.discovery_config.leaseDuration
            check("L15e profile 生效（lease 123s）+ 节点名未被 XML 顶掉",
                  lease15.seconds == 123 and nq15.name() == "xml_by_name",
                  f"lease={lease15.seconds} name={nq15.name()}")
            rp = dds().node("xml_by_name").remove()
            check("L15e 清理 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

            # 重复 load 整体替换（对齐 main G 段）：缓存只含新 profile，
            # 旧档 profile 名消失、新档生效
            xml15b = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                      '<profiles xmlns="http://www.eprosima.com/XMLSchemas/'
                      'fastRTPS_Profiles">\n'
                      '    <participant profile_name="xml_reloaded"'
                      ' is_default_profile="false">\n'
                      '        <rtps><builtin><discovery_config><leaseDuration>'
                      '<sec>999</sec></leaseDuration></discovery_config></builtin></rtps>\n'
                      '    </participant>\n'
                      '</profiles>\n')
            f15b = os.path.join(tmpdir, "xml15b.xml")
            with open(f15b, "w") as fh:
                fh.write(xml15b)
            rp = dds().xml(f15b).load_cfg()
            check("L15f 重复 load Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            check("L15f 缓存整体替换（旧档消失、只含 reloaded）",
                  "xml_reloaded" in handler._xml_cache
                  and "xml_by_name" not in handler._xml_cache
                  and "xml_default" not in handler._xml_cache, "")
            r15b = _facade.api_request(CREATE_NODE, CreateNodeRequest(
                node_name="xml_reloaded", domain_id=0))
            check("L15f 新档 profile 建点 Succeeded/ok",
                  r15b.status == ResStatus.Succeeded and r15b.msg == "ok",
                  str(r15b))
            nq15b = fastdds.DomainParticipantQos()
            handler._nodes["xml_reloaded"].participant_.get_qos(nq15b)
            check("L15f 新档生效（lease 999s）",
                  nq15b.wire_protocol().builtin.discovery_config.
                  leaseDuration.seconds == 999,
                  str(nq15b.wire_protocol().builtin.discovery_config.
                      leaseDuration.seconds))
            rp = dds().node("xml_reloaded").remove()
            check("L15f 清理 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- L16：TCP 直配白盒（TCPv4 locator 照推 + 双通道叠加并存；
        # 传输描述符注入绑定缺通道不适用，差异告知见 FastDDSXmlHelper 文件头）----
        from yomk.dds.FastDDSXmlHelper import (DDSServerInfo,
                                               parse_server_locator)
        items16, err16 = parse_server_locator("10.0.0.2:42100")
        check("L16a TCP 串解析单项",
              err16 == "" and items16 == [DDSServerInfo("10.0.0.2", 42100)],
              repr(items16))
        qos16 = fastdds.DomainParticipantQos()
        err16 = apply_discovery_servers(qos16, "", "10.0.0.2:42100")
        srv16 = qos16.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        addr16 = list(srv16[0].address)[:4] if len(srv16) else []
        check("L16a TCP 通道置 CLIENT + TCPv4 locator（kind/port/address）",
              err16 == ""
              and qos16.wire_protocol().builtin.discovery_config.
              discoveryProtocol == fastdds.DiscoveryProtocol_CLIENT
              and len(srv16) == 1
              and srv16[0].kind == fastdds.LOCATOR_KIND_TCPv4
              and srv16[0].port == 42100
              and addr16 == [10, 0, 0, 2],
              f"kind={srv16[0].kind if srv16 else '-'} "
              f"port={srv16[0].port if srv16 else '-'} addr={addr16}")
        qos16b = fastdds.DomainParticipantQos()
        err16 = apply_discovery_servers(qos16b, "192.168.1.10:7400",
                                        "10.0.0.2:42100")
        srv16b = qos16b.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        check("L16b UDP+TCP 双通道叠加并存按序（UDP 先 TCP 后）",
              err16 == "" and len(srv16b) == 2
              and srv16b[0].kind == fastdds.LOCATOR_KIND_UDPv4
              and srv16b[1].kind == fastdds.LOCATOR_KIND_TCPv4
              and srv16b[0].port == 7400 and srv16b[1].port == 42100,
              f"kinds=[{srv16b[0].kind}, {srv16b[1].kind}]")
        # 绑定实测：m_DiscoveryServers 向量代理 push 后迭代器悬垂（迭代/构造
        # list 段错误），下标访问安全——读回断言一律下标形式，不做 for 迭代

        # ---- L17：QoS 翻译读回矩阵（非哨兵项逐项 + KEEP_ALL depth 跳过 +
        # reader 版同构 + ROS2 三档值逐项）----
        from yomk.msgs.dds import DDSDurability, DDSHistoryKind, DDSLiveliness

        r17 = dds().node("qos_node").domain(0).create()
        check("L17 承载节点建点 Succeeded/ok",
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
        check("L17a writer 注册 Succeeded/ok",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        wq17 = handler._nodes["qos_node"]._pub_topics["qos_w"]["writer"].get_qos(
        )
        check("L17a KEEP_ALL kind + depth 不覆盖（底座 1）",
              wq17.history().kind == fastdds.KEEP_ALL_HISTORY_QOS
              and wq17.history().depth == 1,
              f"kind={wq17.history().kind} depth={wq17.history().depth}")
        check("L17a deadline 500ms/lifespan 2s/lease 3s/"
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
        check("L17b reader 注册 Succeeded/ok（同类型复用）",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        rq17 = handler._nodes["qos_node"]._sub_topics["qos_r"]["reader"].get_qos(
        )
        check("L17b reader 同 profile 读回（history/deadline/lease/liveliness）",
              rq17.history().kind == fastdds.KEEP_ALL_HISTORY_QOS
              and rq17.deadline().period.nanosec == 500_000_000
              and rq17.liveliness().lease_duration.seconds == 3
              and rq17.liveliness().kind ==
              fastdds.MANUAL_BY_TOPIC_LIVELINESS_QOS, "")
        rp17 = dds().node("qos_node").topic("qos_sub10").type(
            YomkDdsStd.MInt32PubSubType()).qos(
            DDSQosProfile.ros2_default_subscriber()).sub_cb(
            lambda d: None).create_sub()
        check("L17c ros2_default_subscriber 注册 Succeeded/ok",
              rp17.status == ResStatus.Succeeded and rp17.msg == "ok",
              str(rp17))
        rq17b = handler._nodes["qos_node"]._sub_topics["qos_sub10"]["reader"].get_qos(
        )
        check("L17c 值逐项（depth 10/BEST_EFFORT/VOLATILE）",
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
        check("L17d ros2_sensor_data 读回（depth 5）",
              rp17.status == ResStatus.Succeeded
              and rq17c.history().depth == 5,
              f"depth={rq17c.history().depth}")
        rp = dds().node("qos_node").remove()
        check("L17 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- L18：同域双节点共存 + 节点层二道防御 ----
        ra18 = _facade.api_request(CREATE_NODE, CreateNodeRequest(
            node_name="lc_a", domain_id=0))
        rb18 = _facade.api_request(CREATE_NODE, CreateNodeRequest(
            node_name="lc_b", domain_id=0))
        check("L18 双节点同域共存（各自独立 participant）",
              ra18.status == ResStatus.Succeeded
              and rb18.status == ResStatus.Succeeded
              and "lc_a" in handler._nodes and "lc_b" in handler._nodes,
              str(ra18))
        rp = dds().node("lc_a").remove()
        check("L18 删 lc_a Succeeded/ok、lc_b 存续",
              rp.status == ResStatus.Succeeded
              and handler._nodes.get("lc_b") is not None, str(rp))
        rp = dds().node("lc_b").remove()
        check("L18 删 lc_b Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        from yomk.dds.FastDDSNode import FastDDSNode
        guard = FastDDSNode()
        first18 = guard.set_domain_id(0, "lc_guard")
        second18 = guard.set_domain_id(0, "lc_guard")
        check("L18 节点层二道防御（第二次 set_domain_id 逐字拒绝）",
              first18 == "" and second18 == "node already initialized",
              f"first={first18!r} second={second18!r}")
        guard.teardown()

        # ---- L19：类型全集补全（余下 10 个标量 + Array 族代表端到端；
        # Seq 与 MultiArray 的 data 为 loanable sequence，绑定缺写入通道
        # （length 赋值不分配 buffer、下标写触发底层 out_of_range 直接
        # abort 进程），不做端到端，差异告知见本文件头）----
        r19 = dds().node("type_node").domain(0).create()
        check("L19 建点 Succeeded/ok",
              r19.status == ResStatus.Succeeded and r19.msg == "ok", str(r19))
        cases19 = [
            # (类型名, 写入值列表)；MInt8 绑定实测：data 走 char 通道，写 int
            # 读回单字符 str（UTF-8 解码失败 surrogateescape），期望值按实测逐字
            ("MByte", [0, 255]),
            ("MChar", ["a", "\x00"]),
            ("MInt8", [-128, 127]),
            ("MInt16", [-32768, 32767]),
            ("MInt32", [-2 ** 31, 2 ** 31 - 1]),
            ("MUInt8", [0, 255]),
            ("MUInt16", [0, 65535]),
            ("MUInt32", [0, 2 ** 32 - 1]),
            ("MUInt64", [0, 2 ** 64 - 1]),
            ("MUChar", [0, 200, 255]),
        ]
        mangle19 = {"MInt8": {-128: "\udc80", 127: "\x7f"}}
        got19 = {name: [] for name, _ in cases19}
        for name, _values in cases19:
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).sub_cb(
                lambda m, n=name: got19[n].append(m.data())).create_sub()
            check(f"L19 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"L19 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # Array 族代表（固定尺寸数组消息，data(list) 整体写入）
        array_cases19 = [
            ("MFloat32Array", [1.5, 2.5, 3.5], 1e-5),
            ("MInt16Array", [-32768, 0, 32767], None),
        ]
        got19a = {name: [] for name, _, _ in array_cases19}
        for name, _values, _tol in array_cases19:
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).sub_cb(
                lambda m, n=name: got19a[n].append(
                    list(m.data()))).create_sub()
            check(f"L19 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"L19 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t19
        _t19.sleep(1.0)   # 12 topic 一次性等发现匹配
        send_ok19 = True
        rp19 = None
        for name, values in cases19:
            for v in values:
                m = getattr(YomkDdsStd, name)()
                m.data(v)
                rp19 = dds().node("type_node").topic(
                    "tt_" + name).data(m).publish()
                if not (rp19.status == ResStatus.Succeeded
                        and rp19.msg == "ok"):
                    send_ok19 = False
        for name, values, _tol in array_cases19:
            m = getattr(YomkDdsStd, name)()
            m.data(values)
            rp19 = dds().node("type_node").topic(
                "tt_" + name).data(m).publish()
            if not (rp19.status == ResStatus.Succeeded and rp19.msg == "ok"):
                send_ok19 = False
        check("L19 全类型逐条发布 Succeeded/ok", send_ok19, str(rp19))
        _deadline19 = _t19.time() + 5.0
        expect_total19 = (sum(len(v) for _, v in cases19)
                          + sum(len(v) for _, v, _ in array_cases19))
        while (sum(len(g) for g in list(got19.values()) + list(got19a.values()))
               < expect_total19 and _t19.time() < _deadline19):
            _t19.sleep(0.1)
        for name, values in cases19:
            recv = got19[name]
            sent = ([mangle19[name][v] for v in values]
                    if name in mangle19 else values)
            ok = len(recv) == len(values) and all(r in sent for r in recv)
            check(f"L19 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv} sent={sent}" if not ok else "")
        for name, values, tol in array_cases19:
            recv = got19a[name]
            if name.startswith("MFloat"):
                ok = (len(recv) == 1 and len(recv[0]) == len(values)
                      and all(_fmatch(r, s, tol)
                              for r, s in zip(recv[0], values)))
            else:
                ok = len(recv) == 1 and list(recv[0]) == values
            check(f"L19 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv}" if not ok else "")
        rp = dds().node("type_node").remove()
        check("L19 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- L20：DS spawn 连通性（Part F 对齐）：spawn 仓库内 fastdds CLI
        # server（argv 与 main 逐字同构：discovery -i 0 -l 127.0.0.1 -p 11811）+
        # A/B 双节点 CLIENT 直配异域（201/202，域号与 server 无关的实证）互通
        # 收发：200ms 周期持续发布覆盖 server 发现收敛窗 + 6s 超时窗收 ≥1 条 →
        # 进程组杀（CLI python + 内层 server 二进制全灭，无孤儿残留；wait 防僵尸）----
        import subprocess
        import signal as _sig20
        import threading as _th20
        import time as _t20
        _repo20 = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        _ds_bin20 = (os.environ.get("YOMKDDS_TEST_DISCOVERY_BIN") or os.path.join(
            _repo20, "thirdparty", "Fast-DDS-3.6.1", "install", "bin", "fastdds"))
        _srv20 = subprocess.Popen(
            [_ds_bin20, "discovery", "-i", "0", "-l", "127.0.0.1", "-p", "11811"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        try:
            _t20.sleep(2.5)
            check("L20 server 启动后存活（提前退出=exec 失败/端口被占，失败回显不静默）",
                  _srv20.poll() is None, f"rc={_srv20.returncode}")
            from yomk.dds.FastDDSNode import FastDDSNode
            from yomk.dds.FastDDSXmlHelper import ParticipantQosSpec
            _na20 = FastDDSNode()
            _e20a = _na20.set_domain_id(
                201, "ds_conn_a", spec=ParticipantQosSpec(
                    udp_server_spec="127.0.0.1:11811"))
            check("L20 节点 A 直配 CLIENT（域 201）→ true", _e20a == "", str(_e20a))
            _nb20 = FastDDSNode()
            _e20b = _nb20.set_domain_id(
                202, "ds_conn_b", spec=ParticipantQosSpec(
                    udp_server_spec="127.0.0.1:11811"))
            check("L20 节点 B 直配 CLIENT（域 202）→ true", _e20b == "", str(_e20b))
            _got20 = []
            check("L20 B 登记 ds_conn_topic 订阅（收到即收集）",
                  _nb20.create_sub_topic(
                      "ds_conn_topic", YomkDdsStd.MStringPubSubType(),
                      lambda d: _got20.append(d.data()), qos=None), "")
            check("L20 A 登记 ds_conn_topic 发布",
                  _na20.create_pub_topic("ds_conn_topic",
                                         YomkDdsStd.MStringPubSubType(),
                                         qos=None), "")
            _stop20 = _th20.Event()

            def _pub_loop20():
                seq = 0
                while not _stop20.is_set():
                    _m = YomkDdsStd.MString()
                    _m.data(f"ds-conn-{seq}")
                    seq += 1
                    _na20.publish("ds_conn_topic", _m)
                    _t20.sleep(0.2)   # 发布线程持续发（200ms 周期）
            _th_pub20 = _th20.Thread(target=_pub_loop20)
            _th_pub20.start()
            _ok20 = False
            _end20 = _t20.time() + 6.0
            while _t20.time() < _end20:
                _t20.sleep(0.1)
                if _got20:
                    _ok20 = True
                    break
            _stop20.set()
            _th_pub20.join()
            check("L20 B 在 6s 超时窗内收到 ≥1 条 A 消息"
                  "（A/B 异域经 server 中继发现互通——域号与 server 无关的实证）",
                  _ok20, f"got={_got20[:3]}")
            _na20.teardown()
            _nb20.teardown()
        finally:
            try:
                os.killpg(_srv20.pid, _sig20.SIGTERM)
                _srv20.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass

        # ---- L21：env 直配 spawn 端到端（Part G 对齐）：spawn server 监听非缺
        # 省端口 11812（哨兵：env 链任何一环断掉都收不到，排除同域多播偶然互通
        # 的假通过）+ setenv 开关与 UDP 串 → create_node 请求不携带 locator（缺省
        # 构造经 env 初始化器自动填充）→ 两节点异域（203/204）互通收发 → unsetenv
        # 收尾 + 进程组杀 ----
        os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = "true"
        os.environ["YOMKDDS_UDP_DISCOVER_SERVERS"] = "127.0.0.1:11812"
        os.environ.pop("YOMKDDS_TCP_DISCOVER_SERVERS", None)
        _srv21 = subprocess.Popen(
            [_ds_bin20, "discovery", "-i", "0", "-l", "127.0.0.1", "-p", "11812"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        try:
            _t20.sleep(2.5)
            check("L21 server 启动后存活（UDP 11812 监听，提前退出=exec 失败/端口被占）",
                  _srv21.poll() is None, f"rc={_srv21.returncode}")
            _req21 = CreateNodeRequest(node_name="env_probe")
            check("L21 CreateNodeRequest 缺省构造读 env → udp 串 127.0.0.1:11812",
                  _req21.udp_discover_server_locator == "127.0.0.1:11812",
                  repr(_req21.udp_discover_server_locator))
            _r21p = _facade.api_request(
                CREATE_NODE, CreateNodeRequest(
                    node_name="env_pub_node", domain_id=203))
            check("L21 env_pub_node 建点 Succeeded/ok（请求不带 locator，经 env 直配）",
                  _r21p.status == ResStatus.Succeeded and _r21p.msg == "ok",
                  str(_r21p))
            _r21s = _facade.api_request(
                CREATE_NODE, CreateNodeRequest(
                    node_name="env_sub_node", domain_id=204))
            check("L21 env_sub_node 建点 Succeeded/ok",
                  _r21s.status == ResStatus.Succeeded and _r21s.msg == "ok",
                  str(_r21s))
            _got21 = []
            _r21sub = _facade.api_request(
                CREATE_SUB_TOPIC, CreateSubTopicRequest(
                    node_name="env_sub_node", topic_name="ds_env_topic",
                    type=YomkDdsStd.MStringPubSubType(),
                    callback=lambda d: _got21.append(d.data()), qos=None))
            check("L21 env_sub_node 登记 ds_env_topic 订阅",
                  _r21sub.status == ResStatus.Succeeded, str(_r21sub))
            _r21pub = _facade.api_request(
                CREATE_PUB_TOPIC, CreatePubTopicRequest(
                    node_name="env_pub_node", topic_name="ds_env_topic",
                    type=YomkDdsStd.MStringPubSubType(), qos=None))
            check("L21 env_pub_node 登记 ds_env_topic 发布",
                  _r21pub.status == ResStatus.Succeeded, str(_r21pub))
            _stop21 = _th20.Event()

            def _pub_loop21():
                seq = 0
                while not _stop21.is_set():
                    _m = YomkDdsStd.MString()
                    _m.data(f"env-{seq}")
                    seq += 1
                    _facade.api_request(
                        PUBLISH, PublishRequest(
                            node_name="env_pub_node",
                            topic_name="ds_env_topic", data=_m))
                    _t20.sleep(0.2)
            _th_pub21 = _th20.Thread(target=_pub_loop21)
            _th_pub21.start()
            _ok21 = False
            _end21 = _t20.time() + 6.0
            while _t20.time() < _end21:
                _t20.sleep(0.1)
                if _got21:
                    _ok21 = True
                    break
            _stop21.set()
            _th_pub21.join()
            check("L21 env_sub_node 在 6s 超时窗内收到 ≥1 条"
                  "（无 locator 请求经 env 直配互通的实证——env 链路全通）",
                  _ok21, f"got={_got21[:3]}")
            _r21d1 = _facade.api_request(
                DELETE_NODE, String(value="env_pub_node"))
            _r21d2 = _facade.api_request(
                DELETE_NODE, String(value="env_sub_node"))
            check("L21 两节点删除 Succeeded/ok",
                  _r21d1.status == ResStatus.Succeeded
                  and _r21d2.status == ResStatus.Succeeded,
                  f"{_r21d1} {_r21d2}")
        finally:
            os.environ.pop("YOMKDDS_USE_DISCOVER_SERVER", None)
            os.environ.pop("YOMKDDS_UDP_DISCOVER_SERVERS", None)
            os.environ.pop("YOMKDDS_TCP_DISCOVER_SERVERS", None)
            try:
                os.killpg(_srv21.pid, _sig20.SIGTERM)
                _srv21.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n节点生命周期测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
