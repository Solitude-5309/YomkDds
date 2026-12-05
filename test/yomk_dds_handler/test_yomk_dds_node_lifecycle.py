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
      主题重名拒绝、未累积 type 失败逐字、teardown 清表。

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
from yomk.msgs.dds import CreateNodeRequest, DDSQosProfile  # noqa: E402
from yomk.url.dds import CREATE_NODE                   # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
handler_mod = sys.modules["yomk.dds.YomkDdsHandler"]   # noqa: E402  模块对象（import as 会被包属性遮蔽）
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402  idl/std_msgs.idl 生成的类型模块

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

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n节点生命周期测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
