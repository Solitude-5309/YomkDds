#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_handler_lifecycle.py —— load_cfg 与直配生命周期测试（真 DDS）

覆盖（对齐 main 分支 HandlerLifecycle 全部条目 + NodeLifecycle 直配/XML
白盒条目；T5 系自 handler 测试迁入、L14/L15 自节点生命周期测试迁入，
归属本文件）：
  T5  /load_cfg 守卫链逐字（None/异类/空路径/不可读/空文件/坏 XML rc 整值
      回显）+ xmlCache 三态（初始空/两类失败不落缓存）+ 合法 load 缓存
      整体替换 + LoadCfgRequest 环境回落矩阵（总开关门控）+
      xml(path).load_cfg() 显式路径链式（路径直用不读 env）；
  L14 load_cfg 前后时序与非法直配容错：load 前建点成功（时序零依赖）、
      load 合法后建点成功（合成链不阻断）、非法直配串建点失败逐字且不
      登记、apply_discovery_servers 白盒（非法串早退不改 qos/合法串置
      CLIENT + UDP locator ip/port 逐项读回，直配路径 IP 在前 4 字节）；
  L15 XML profiles 三级提取链（白盒按名命中/默认档兑底/全落空重置
      DEFAULT/空串直返）、load_cfg 端到端同名 profile 生效（leaseDuration
      读回 + 节点名不被 XML 顶掉）、重复 load 缓存整体替换（旧档消失
      新档生效）。

真 DDS 说明：L14a/c、L15e/f 段创建真实 participant（域 0）；T5 系的解析
校验加载绑定工厂（load_XML_profiles_file）但不创建任何 DDS 资源。
资源随进程退出由 server().shutdown() 统一回收。

风格：与 test_yomk_dds_handler_contract.py / test_yomk_dds_node_lifecycle.py 同构——
check 函数 + 失败计数，逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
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
from yomk.msgs.dds import (CreateNodeRequest, LoadCfgRequest,  # noqa: E402
                           use_xml_profile)
from yomk.url.dds import CREATE_NODE, LOAD_CFG         # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
handler_mod = sys.modules["yomk.dds.YomkDdsHandler"]   # noqa: E402  模块对象（import as 会被包属性遮蔽）
import fastdds                                         # noqa: E402  qos 白盒读回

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
    # srv_ptr 形态注册：持 handler 引用以断言 _xml_cache / _nodes 内部登记
    handler = YomkDdsHandler(server().instance())
    try:
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- T5：/load_cfg 守卫链逐字 + 缓存整体替换 + 环境回落（真路由）----
        # B.2 补缺：未 load → xmlCache 空串（进程内初始态）
        check("T5-0 未 load 缓存为空串", handler._xml_cache == "",
              repr(handler._xml_cache))
        r_guard = server().url(LOAD_CFG).msg(None).request()
        check("T5a None 文案 = 框架 unpack 串",
              r_guard.msg == "msg is not yomk.msgs.LoadCfgRequest, got 'null'",
              repr(r_guard.msg))

        r_str = server().url(LOAD_CFG).msg("str_pkg").request()
        check("T5b 异类文案 got 'str'",
              r_str.msg == "msg is not yomk.msgs.LoadCfgRequest, got 'str'",
              repr(r_str.msg))

        r_empty = server().url(LOAD_CFG).msg(
            LoadCfgRequest(xml_path="")).request()
        check("T5c 显式空路径逐字", r_empty.status == ResStatus.Failed
              and r_empty.msg == "xml path is empty", repr(r_empty.msg))

        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            miss = os.path.join(tmpdir, "missing.xml")
            r_miss = server().url(LOAD_CFG).msg(
                LoadCfgRequest(xml_path=miss)).request()
            check("T5d 不可读路径逐字", r_miss.status == ResStatus.Failed
                  and r_miss.msg == f"xml file [{miss}] not readable",
                  repr(r_miss.msg))
            # B.5 补缺：失败 load 不落缓存（not readable 后仍空）
            check("T5d 失败 load 不落缓存", handler._xml_cache == "",
                  repr(handler._xml_cache))

            blank = os.path.join(tmpdir, "blank.xml")
            open(blank, "w").close()
            r_blank = server().url(LOAD_CFG).msg(
                LoadCfgRequest(xml_path=blank)).request()
            check("T5e 空文件逐字", r_blank.status == ResStatus.Failed
                  and r_blank.msg == f"xml file [{blank}] is empty",
                  repr(r_blank.msg))

            bad = os.path.join(tmpdir, "bad.xml")
            with open(bad, "w") as f:
                f.write("<not-valid")
            r_bad = server().url(LOAD_CFG).msg(
                LoadCfgRequest(xml_path=bad)).request()
            check("T5f 坏格式 XML rc 整值回显", r_bad.status == ResStatus.Failed
                  and r_bad.msg == f"load_XML_profiles_file [{bad}] failed, rc=1",
                  repr(r_bad.msg))
            # B.10 补缺：非法 XML 不落缓存
            check("T5f 非法 XML 不落缓存", handler._xml_cache == "",
                  repr(handler._xml_cache))

            good = os.path.join(tmpdir, "good.xml")
            raw = ('<?xml version="1.0" encoding="UTF-8" ?>\n'
                   '<dds xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">\n'
                   '  <profiles>\n'
                   '    <participant profile_name="test_profile" is_default_profile="false">\n'
                   '      <rtps><name>xml_test_node</name></rtps>\n'
                   '    </participant>\n'
                   '  </profiles>\n'
                   '</dds>\n')
            with open(good, "w") as f:
                f.write(raw)
            r_ok = server().url(LOAD_CFG).msg(
                LoadCfgRequest(xml_path=good)).request()
            check("T5g 合法 profiles Succeeded/ok",
                  r_ok.status == ResStatus.Succeeded and r_ok.msg == "ok",
                  str(r_ok))
            check("T5g 缓存整体替换为文件 raw 串", handler._xml_cache == raw,
                  repr(handler._xml_cache[:40]))

        # T5h LoadCfgRequest 环境回落矩阵（构造期断言，try/finally 还原 env）
        xml_env_keys = ("YOMKDDS_USE_XML_PROFILE", "YOMKDDS_XML_PROFILE_PATH")
        saved_xml_env = {k: os.environ.get(k) for k in xml_env_keys}
        try:
            for k in xml_env_keys:
                os.environ.pop(k, None)
            check("T5h 未设置 → 空串", LoadCfgRequest().xml_path == "",
                  repr(LoadCfgRequest().xml_path))

            os.environ["YOMKDDS_XML_PROFILE_PATH"] = "/cfg/profile.xml"
            check("T5h 开关关忽略 env", LoadCfgRequest().xml_path == "",
                  repr(LoadCfgRequest().xml_path))

            os.environ["YOMKDDS_USE_XML_PROFILE"] = "true"
            check("T5h 开关开读 env 原值",
                  LoadCfgRequest().xml_path == "/cfg/profile.xml",
                  repr(LoadCfgRequest().xml_path))

            os.environ["YOMKDDS_USE_XML_PROFILE"] = "TRUE"
            check("T5h 开关 TRUE 大小写不敏感", use_xml_profile() is True)
            os.environ["YOMKDDS_USE_XML_PROFILE"] = "1"
            check("T5h 开关 1 开", use_xml_profile() is True)
            os.environ["YOMKDDS_USE_XML_PROFILE"] = "yes"
            check("T5h 开关 yes 关", use_xml_profile() is False)

            os.environ.pop("YOMKDDS_XML_PROFILE_PATH", None)
            check("T5h 开关开 env 未设置 → 空串",
                  LoadCfgRequest().xml_path == "",
                  repr(LoadCfgRequest().xml_path))

            req = LoadCfgRequest(xml_path="/explicit/path.xml")
            check("T5h 显式传参覆盖 env", req.xml_path == "/explicit/path.xml",
                  repr(req.xml_path))

            # T5i xml(path).load_cfg() 显式路径链式：路径直用不读 env
            # （此时两键已清空——若实现误读 env 会回落空路径失败，用例可抓）
            with tempfile.TemporaryDirectory() as tmpdir2:
                explicit = os.path.join(tmpdir2, "explicit.xml")
                raw_x = ('<dds xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">'
                         '<profiles><participant profile_name="p_x" '
                         'is_default_profile="false"><rtps><name>nx</name></rtps>'
                         '</participant></profiles></dds>')
                with open(explicit, "w") as f:
                    f.write(raw_x)
                r_xml = dds().xml(explicit).load_cfg()
                check("T5i 显式路径链式 Succeeded/ok",
                      r_xml.status == ResStatus.Succeeded and r_xml.msg == "ok",
                      str(r_xml))
                check("T5i 显式路径缓存整体替换", handler._xml_cache == raw_x,
                      repr(handler._xml_cache[:40]))
        finally:
            for k, v in saved_xml_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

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

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\nload_cfg 与直配生命周期测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
