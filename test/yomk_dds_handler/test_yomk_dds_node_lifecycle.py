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
  （L7-L13 主题/发布/借出/类型冲突/多类型边界段已按 main 分支测试分类
      迁出：发布与订阅端点及守卫 → test_yomk_dds_topic.py A1/A2/A3/MC3/P1，
      借出/归还 → test_yomk_dds_loan.py LB/LC，多类型边界 →
      test_yomk_dds_types.py TB1）；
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
  （L17 QoS 翻译读回矩阵段已迁 test_yomk_dds_topic.py B4）；
  L18 同域双节点共存（对齐 main NodeLifecycle node_a/node_b）+ 节点层
      二道防御（绕过 handler 查重直调 set_domain_id 第二次逐字拒绝）；
  （L19 类型全集段已迁 test_yomk_dds_types.py TB2；Seq 与 MultiArray 的
      data 为 loanable sequence、绑定缺写入通道不做端到端的差异告知
      随段迁入该文件头）；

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
from yomk.msgs.dds import (CreateNodeRequest,          # noqa: E402
                           CreatePubTopicRequest, CreateSubTopicRequest,
                           PublishRequest)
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
        # C.21-24 补缺：UDP locator ip/port 逐项读回（直配路径 IP 在前 4 字节）
        srv14 = qos14.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        check("L14i UDP locator ip/port 逐项读回（kind/port/address）",
              srv14[0].kind == fastdds.LOCATOR_KIND_UDPv4
              and srv14[0].port == 7400
              and list(srv14[0].address)[:4] == [127, 0, 0, 1],
              f"kind={srv14[0].kind} port={srv14[0].port} "
              f"addr={list(srv14[0].address)[:4]}")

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
        check("L18 节点层首次 set_domain_id 成功（C.18）+ 第二次逐字拒绝"
              "（C.19 二道防御）",
              first18 == "" and second18 == "node already initialized",
              f"first={first18!r} second={second18!r}")
        guard.teardown()
        # C.20 补缺：UINT32_MAX 非法域直调 → create_participant 失败 err 回显
        # （participant 保持 null，服务层前置校验外的节点层兜底分支）
        bad18 = FastDDSNode()
        bad18_err = bad18.set_domain_id(4294967295, "lc_guard_bad")
        check("L18 节点层 UINT32_MAX 拒绝（create_participant 失败 err 回显）",
              bad18_err == "setDomainId error", repr(bad18_err))
        bad18.teardown()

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

        # ---- L22：域号与节点名合法边界建删（对齐 main C.7-10/C.14-17；
        # 越界拒绝 C.11-13 已由 L 系/T2 覆盖）----
        r22a = dds().node("node_d0").domain(0).create()
        check("L22 domain 0 建点 Succeeded/ok（有效域下界）",
              r22a.status == ResStatus.Succeeded and r22a.msg == "ok",
              str(r22a))
        rp = dds().node("node_d0").remove()
        check("L22 domain 0 删除 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        r22b = dds().node("node_d232").domain(232).create()
        check("L22 domain 232 建点 Succeeded/ok（有效域上界，"
              "FastDDS 端口算术上限）",
              r22b.status == ResStatus.Succeeded and r22b.msg == "ok",
              str(r22b))
        rp = dds().node("node_d232").remove()
        check("L22 domain 232 删除 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        r22c = dds().node("x").domain(0).create()
        check("L22 单字符名 x 建点 Succeeded/ok",
              r22c.status == ResStatus.Succeeded and r22c.msg == "ok",
              str(r22c))
        rp = dds().node("x").remove()
        check("L22 单字符名删除 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        long_name = "N" * 1024
        r22d = dds().node(long_name).domain(0).create()
        check("L22 1024B 超长名建点 Succeeded/ok（无长度校验）",
              r22d.status == ResStatus.Succeeded and r22d.msg == "ok",
              str(r22d))
        rp = dds().node(long_name).remove()
        check("L22 超长名删除 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- L23：直配白盒补缺口（对齐 main C.31-33 多 server 逐项按序 +
        # C.41-45 开关矩阵 + C.50 双默认档 + C.55-57 Part E 双通道合并；
        # TCP 传输描述符注入=绑定缺通道，能力边界差异告知见 helper 文件头）----
        from yomk.msgs.dds import use_discover_server

        # C.31-33：多 server 4 项逐项按序读回（下标形式——向量代理迭代段错误，
        # 防御形态见 L16 尾注）
        qos23 = fastdds.DomainParticipantQos()
        err23 = apply_discovery_servers(
            qos23, "192.168.1.10:7400;192.168.1.11:7401",
            "10.0.0.2:42100;10.0.0.3:42101")
        srv23 = qos23.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        check("L23 多 server size==4（UDP 先于 TCP 按序）",
              err23 == "" and len(srv23) == 4
              and srv23[0].kind == fastdds.LOCATOR_KIND_UDPv4
              and srv23[1].kind == fastdds.LOCATOR_KIND_UDPv4
              and srv23[2].kind == fastdds.LOCATOR_KIND_TCPv4
              and srv23[3].kind == fastdds.LOCATOR_KIND_TCPv4,
              f"err={err23!r} size={len(srv23)}")
        check("L23 多 server 逐项 ip/port 按序读回（下标形式）",
              srv23[0].port == 7400
              and list(srv23[0].address)[:4] == [192, 168, 1, 10]
              and srv23[1].port == 7401
              and list(srv23[1].address)[:4] == [192, 168, 1, 11]
              and srv23[2].port == 42100
              and list(srv23[2].address)[:4] == [10, 0, 0, 2]
              and srv23[3].port == 42101
              and list(srv23[3].address)[:4] == [10, 0, 0, 3],
              f"ports={[srv23[i].port for i in range(4)]}")

        # C.41-45：USE_DISCOVER_SERVER 开关矩阵（构造期 helper 直调，
        # try/finally 还原 env）
        saved23 = os.environ.get("YOMKDDS_USE_DISCOVER_SERVER")
        try:
            for _v23, _want23 in (("TRUE", True), ("1", True),
                                  ("yes", False), ("", False)):
                os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = _v23
                check(f"L23 开关 {_v23!r} → {_want23}",
                      use_discover_server() is _want23,
                      str(use_discover_server()))
            os.environ.pop("YOMKDDS_USE_DISCOVER_SERVER", None)
            check("L23 开关 unset → False",
                  use_discover_server() is False, "")
        finally:
            if saved23 is None:
                os.environ.pop("YOMKDDS_USE_DISCOVER_SERVER", None)
            else:
                os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = saved23

        # C.50：双默认档 → 首个默认档生效（raw 串直提路径取首个，实测固化）
        xml23_dual = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                      '<profiles xmlns="http://www.eprosima.com/XMLSchemas/'
                      'fastRTPS_Profiles">\n'
                      '  <participant profile_name="def_a"'
                      ' is_default_profile="true">\n'
                      '    <rtps><builtin><discovery_config><leaseDuration>'
                      '<sec>456</sec></leaseDuration></discovery_config>'
                      '</builtin></rtps>\n'
                      '  </participant>\n'
                      '  <participant profile_name="def_b"'
                      ' is_default_profile="true">\n'
                      '    <rtps><builtin><discovery_config><leaseDuration>'
                      '<sec>789</sec></leaseDuration></discovery_config>'
                      '</builtin></rtps>\n'
                      '  </participant>\n'
                      '</profiles>\n')
        qos23d = fastdds.DomainParticipantQos()
        participant_qos_from_xml(qos23d, "no_such_node", xml23_dual)
        lease23d = qos23d.wire_protocol().builtin.discovery_config.leaseDuration
        check("L23 双默认档 → 先档生效（lease 456，raw 串直提取首个默认档，"
              "实测固化）",
              lease23d.seconds == 456, f"lease={lease23d.seconds}")

        # C.55-57：Part E 双通道合并——XML discoveryServersList 提取打底
        # → 直配重建覆盖（合并语义：直配 > XML 打底）
        xml23_srv = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                     '<profiles xmlns="http://www.eprosima.com/XMLSchemas/'
                     'fastRTPS_Profiles">\n'
                     '  <participant profile_name="xml_with_servers"'
                     ' is_default_profile="false">\n'
                     '    <rtps><builtin><discovery_config>\n'
                     '      <leaseDuration><sec>789</sec></leaseDuration>\n'
                     '      <discoveryServersList>\n'
                     '        <locator><udpv4><address>192.168.1.1</address>'
                     '<port>7411</port></udpv4></locator>\n'
                     '      </discoveryServersList>\n'
                     '    </discovery_config></builtin></rtps>\n'
                     '  </participant>\n'
                     '</profiles>\n')
        qos23e = fastdds.DomainParticipantQos()
        participant_qos_from_xml(qos23e, "xml_with_servers", xml23_srv)
        srv23e = qos23e.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        check("L23 XML discoveryServersList 提取打底 → size==1 UDPv4 7411"
              "（XML 提取路径 IP 在 offset 12-15，绑定 IPLocator 约定）",
              len(srv23e) == 1
              and srv23e[0].kind == fastdds.LOCATOR_KIND_UDPv4
              and srv23e[0].port == 7411
              and list(srv23e[0].address)[12:16] == [192, 168, 1, 1],
              f"size={len(srv23e)} port={srv23e[0].port if srv23e else '-'} "
              f"addr={list(srv23e[0].address)[12:16] if srv23e else '-'}")
        err23e = apply_discovery_servers(qos23e, "10.0.0.1:1234", "")
        srv23f = qos23e.wire_protocol().builtin.discovery_config.m_DiscoveryServers
        check("L23 直配覆盖 XML → 列表重建 size==1 10.0.0.1:1234 + CLIENT"
              "（直配 > XML 打底合并语义）",
              err23e == ""
              and qos23e.wire_protocol().builtin.discovery_config.
              discoveryProtocol == fastdds.DiscoveryProtocol_CLIENT
              and len(srv23f) == 1
              and srv23f[0].port == 1234
              and list(srv23f[0].address)[:4] == [10, 0, 0, 1],
              f"size={len(srv23f)} port={srv23f[0].port if srv23f else '-'} "
              f"addr={list(srv23f[0].address)[:4] if srv23f else '-'}")

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n节点生命周期测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
