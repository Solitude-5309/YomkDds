#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_handler.py —— YomkDdsHandler 服务层测试（DDS-free）

覆盖：
  T1  /get_version 正常路径（Succeeded + "ok" + 版本串前缀 "YomkDds v" + 不含 "(WIP)"）；
  T1b /get_version 忽略载荷（None / 异类包均同 T1）；
  T2  /create_node 守卫链逐字（None/异类载荷框架 unpack 判假文案、空名、域号越界含负值）；
  T3b 未知 URL Failed（框架路由回归）；
  T4  CreateNodeRequest 环境缺省矩阵（缺省域号解析 / 直配总开关 / 缺省直配串，
      构造期断言，try/finally 还原 env）；
  T5  /load_cfg 守卫链逐字（None/异类/空路径/不可读/空文件/坏 XML rc 整值回显）
      + 缓存整体替换断言 + LoadCfgRequest 环境回落矩阵（总开关门控）
      + xml(path).load_cfg() 显式路径链式（路径直用不读 env）；
  T6  /delete_node 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      String 包未知名 "node [x] not exists"；真删路径归生命周期 L6）；
  T7  /create_pub_topic 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      未知名 "node [x] not exists"；真建路径归生命周期 L7）；
  T8  /create_sub_topic 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      未知名 "node [x] not exists"；真建路径归生命周期 L8）；
  T9  /publish 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      未知名 "node [x] not exists"；真发路径归生命周期 L9）；
  T10 /loan 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      未知名 "node [x] not exists"；真借路径归生命周期 L10）；
  T11 /return_loan 守卫链与未知名（None/异类载荷框架 unpack 判假文案、
      未知名 "node [x] not exists"；真归路径归生命周期 L11）；
  T12 func_infos 内省 9 端点齐全（对齐 main HandlerContract 内省断言）；
  T13 直配串解析白盒矩阵 parse_server_locator（合法单项缺省/显式端口/
      多项 + 非法四类逐字：空项/空 ip/非法 port/越界 port；纯函数零绑定）。

DDS-free 保证：/get_version 纯查询不碰 DDS（不创建 participant）；/create_node
用例全部在端点校验段返回（载荷类型守卫/空名/域号越界均不触达建点），T4 仅构造
载荷对象；T5 的解析校验加载绑定工厂（load_XML_profiles_file）但不创建任何
participant/节点；T6 未知名查表失败不触达删除——本文件全程不创建真实 DDS
资源，节点生命周期（真 DDS）归 test_yomk_dds_node_lifecycle.py。

风格：与 test_dds.py / test_fastdds.py 同构——check 函数 + 失败计数，
逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
"""

import os
import sys

# 安装树导入引导：固定从 $YOMK_PREFIX_PATH（缺省 /opt/yomk）site-packages 导入
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server                          # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs import String                           # noqa: E402
from yomk.msgs.dds import (                            # noqa: E402
    CreateNodeRequest, CreatePubTopicRequest, CreateSubTopicRequest,
    LoadCfgRequest, LoanRequest, PublishRequest, ReturnLoanRequest,
    use_discover_server, use_xml_profile)
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
from yomk.dds import __version__ as dds_version        # noqa: E402
from yomk.dds.FastDDSXmlHelper import parse_server_locator  # noqa: E402
from yomk.url.dds import CREATE_NODE, GET_VERSION, LOAD_CFG  # noqa: E402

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
    try:
        # srv_ptr 形态持服务实例引用：T5g 经 handler._xml_cache 断言缓存整体替换
        handler = YomkDdsHandler(server().instance())
        ret = server().srv_ptr(handler).add()
        assert ret == 0, f"srv_ptr(handler).add() == {ret}"

        # ---- T1：/get_version 正常路径（builder 链式入口）----
        ver = dds().version()
        check("T1 status == Succeeded", ver.status ==
              ResStatus.Succeeded, str(ver.status))
        check("T1 msg == ok", ver.msg == "ok", repr(ver.msg))
        expect = f"YomkDds v{dds_version}"
        check("T1 data 前缀 YomkDds v",
              isinstance(ver.data, str) and ver.data.startswith("YomkDds v"),
              repr(ver.data))
        check("T1 data 精确值（版本单一来源 _version.py 注入）", ver.data == expect,
              f"expect {expect!r}")
        check("T1 版本串不含 (WIP)", "(WIP)" not in str(ver.data))

        # ---- T1b：/get_version 忽略载荷（统一请求接口，None / 异类包）----
        ver_none = server().url(GET_VERSION).msg(None).request()
        check("T1b 传 None 同 T1",
              ver_none.status == ResStatus.Succeeded and ver_none.msg == "ok"
              and ver_none.data == expect, str(ver_none))

        class FakePkg:
            pass  # 异类包：非 dds 域载荷（该端点无载荷结构体，任意包均忽略）

        ver_fake = server().url(GET_VERSION).msg(FakePkg()).request()
        check("T1b 传异类包同 T1",
              ver_fake.status == ResStatus.Succeeded and ver_fake.msg == "ok"
              and ver_fake.data == expect, str(ver_fake))

        # ---- T2：/create_node 守卫链逐字（真路由；全部在端点校验段返回）----
        r_guard = server().url(CREATE_NODE).msg(None).request()
        check("T2a None 载荷 Failed", r_guard.status == ResStatus.Failed,
              str(r_guard.status))
        check("T2a None 文案 = 框架 unpack 串",
              r_guard.msg == "msg is not yomk.msgs.CreateNodeRequest, got 'null'",
              repr(r_guard.msg))

        r_str = server().url(CREATE_NODE).msg("str_pkg").request()
        check("T2b 异类载荷 Failed", r_str.status == ResStatus.Failed,
              str(r_str.status))
        check("T2b 异类文案 got 'str'",
              r_str.msg == "msg is not yomk.msgs.CreateNodeRequest, got 'str'",
              repr(r_str.msg))

        r_empty = server().url(CREATE_NODE).msg(
            CreateNodeRequest(node_name="", domain_id=0)).request()
        check("T2c 空名逐字", r_empty.status == ResStatus.Failed
              and r_empty.msg == "node name is empty", repr(r_empty.msg))

        r_hi = server().url(CREATE_NODE).msg(
            CreateNodeRequest(node_name="x", domain_id=233)).request()
        check("T2d 域上界逐字", r_hi.status == ResStatus.Failed
              and r_hi.msg == "domainId [233] out of valid range [0,232]",
              repr(r_hi.msg))

        r_neg = server().url(CREATE_NODE).msg(
            CreateNodeRequest(node_name="x", domain_id=-1)).request()
        check("T2e 域负值同拦逐字", r_neg.status == ResStatus.Failed
              and r_neg.msg == "domainId [-1] out of valid range [0,232]",
              repr(r_neg.msg))

        # ---- T3b：未知 URL Failed（框架路由回归）----
        from yomk.server import _facade
        resp_miss = _facade.api_request("/YomkDdsHandler/not_registered", None)
        check("T3b 未知 URL Failed", resp_miss.status ==
              ResStatus.Failed, str(resp_miss))

        # ---- T4：CreateNodeRequest 环境缺省矩阵（构造期断言，try/finally 还原 env）----
        env_keys = ("YOMKDDS_DDS_DOMAIN_ID", "YOMKDDS_USE_DISCOVER_SERVER",
                    "YOMKDDS_UDP_DISCOVER_SERVERS", "YOMKDDS_TCP_DISCOVER_SERVERS")
        saved_env = {k: os.environ.get(k) for k in env_keys}
        try:
            # E1 缺省域号（strtoul 语义：前导空白/正号可接受，非法/越界/负值回落 0）
            os.environ.pop("YOMKDDS_DDS_DOMAIN_ID", None)
            check("T4-E1 未设置 → 0",
                  CreateNodeRequest(node_name="e1").domain_id == 0)
            for raw, expect_id in [("", 0), ("12abc", 0), ("-1", 0), ("233", 0),
                                   ("0", 0), ("232", 232), ("+5", 5),
                                   (" 5", 5), ("012", 12)]:
                os.environ["YOMKDDS_DDS_DOMAIN_ID"] = raw
                check(f"T4-E1 {raw!r} → {expect_id}",
                      CreateNodeRequest(node_name="e1").domain_id == expect_id,
                      str(CreateNodeRequest(node_name="e1").domain_id))

            # E2 直配总开关（整串 lower 后 == "true" 或 "1"）
            os.environ.pop("YOMKDDS_USE_DISCOVER_SERVER", None)
            check("T4-E2 未设置 → 关", use_discover_server() is False)
            for raw, expect_on in [("true", True), ("TRUE", True), ("True", True),
                                   ("1", True), ("0", False), ("yes", False),
                                   ("false", False), ("", False)]:
                os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = raw
                check(f"T4-E2 {raw!r} → {'开' if expect_on else '关'}",
                      use_discover_server() is expect_on)

            # E3 缺省直配串（开关开取 env 原值/未设置空串；开关关忽略 env 恒空串；
            # 显式传参直用不读 env）——先清空四键，隔离 E1/E2 遗留
            for k in env_keys:
                os.environ.pop(k, None)
            os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = "true"
            os.environ["YOMKDDS_UDP_DISCOVER_SERVERS"] = "192.168.1.10;192.168.1.11:11812"
            os.environ["YOMKDDS_TCP_DISCOVER_SERVERS"] = "192.168.2.10:12100"
            req = CreateNodeRequest(node_name="e3")
            check("T4-E3 开关开 UDP 读 env 原值",
                  req.udp_discover_server_locator == "192.168.1.10;192.168.1.11:11812",
                  repr(req.udp_discover_server_locator))
            check("T4-E3 开关开 TCP 读 env 原值",
                  req.tcp_discover_server_locator == "192.168.2.10:12100",
                  repr(req.tcp_discover_server_locator))
            check("T4-E3 domain_id 未设置回落 0", req.domain_id == 0,
                  str(req.domain_id))

            os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = "false"
            os.environ.pop("YOMKDDS_UDP_DISCOVER_SERVERS", None)
            req = CreateNodeRequest(node_name="e3")
            check("T4-E3 开关关 UDP 空串（env 已设置也忽略）",
                  req.udp_discover_server_locator == "",
                  repr(req.udp_discover_server_locator))
            check("T4-E3 开关关 TCP 空串",
                  req.tcp_discover_server_locator == "",
                  repr(req.tcp_discover_server_locator))

            os.environ["YOMKDDS_USE_DISCOVER_SERVER"] = "true"
            os.environ.pop("YOMKDDS_TCP_DISCOVER_SERVERS", None)
            check("T4-E3 开关开 env 未设置 → 空串",
                  CreateNodeRequest(
                      node_name="e3").tcp_discover_server_locator == "",
                  repr(CreateNodeRequest(node_name="e3").tcp_discover_server_locator))

            req = CreateNodeRequest(node_name="e3", domain_id=7,
                                    udp_discover_server_locator="10.0.0.1",
                                    tcp_discover_server_locator="10.0.0.2:12100")
            check("T4-E3 显式传参覆盖 env",
                  req.domain_id == 7
                  and req.udp_discover_server_locator == "10.0.0.1"
                  and req.tcp_discover_server_locator == "10.0.0.2:12100",
                  f"{req.domain_id}, {req.udp_discover_server_locator!r}, "
                  f"{req.tcp_discover_server_locator!r}")
        finally:
            for k, v in saved_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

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

        # ---- T6：/delete_node 守卫链与未知名（DDS-free；_nodes 全程空表）----
        # T6a-b 载荷类型守卫（判假文案由框架 unpack 生成）；T6c 未知名查表
        # 失败逐字。真删路径归生命周期测试 L6。
        r6 = handler.delete_node(None)
        check("T6a None 判假逐字",
              r6.status == ResStatus.Failed
              and r6.msg == "msg is not yomk.msgs.String, got 'null'",
              repr(r6.msg))
        r6 = handler.delete_node("str_pkg")
        check("T6b 异类判假逐字",
              r6.status == ResStatus.Failed
              and r6.msg == "msg is not yomk.msgs.String, got 'str'",
              repr(r6.msg))
        r6 = handler.delete_node(String("ghost"))
        check("T6c 未知名逐字", r6.status == ResStatus.Failed
              and r6.msg == "node [ghost] not exists", repr(r6.msg))

        # ---- T7：/create_pub_topic 守卫链与未知名（DDS-free；_nodes 全程
        # 空表，未知名查表失败不触达注册；真建路径归生命周期 L7）----
        r7 = handler.create_pub_topic(None)
        check("T7a None 判假逐字",
              r7.status == ResStatus.Failed
              and r7.msg == "msg is not yomk.msgs.CreatePubTopicRequest, got 'null'",
              repr(r7.msg))
        r7 = handler.create_pub_topic("str_pkg")
        check("T7b 异类判假逐字",
              r7.status == ResStatus.Failed
              and r7.msg == "msg is not yomk.msgs.CreatePubTopicRequest, got 'str'",
              repr(r7.msg))
        r7 = handler.create_pub_topic(
            CreatePubTopicRequest(node_name="ghost", topic_name="t"))
        check("T7c 未知名逐字", r7.status == ResStatus.Failed
              and r7.msg == "node [ghost] not exists", repr(r7.msg))

        # ---- T8：/create_sub_topic 守卫链与未知名（DDS-free；_nodes 全程
        # 空表，未知名查表失败不触达注册；真建路径归生命周期 L8）----
        r8 = handler.create_sub_topic(None)
        check("T8a None 判假逐字",
              r8.status == ResStatus.Failed
              and r8.msg == "msg is not yomk.msgs.CreateSubTopicRequest, got 'null'",
              repr(r8.msg))
        r8 = handler.create_sub_topic("str_pkg")
        check("T8b 异类判假逐字",
              r8.status == ResStatus.Failed
              and r8.msg == "msg is not yomk.msgs.CreateSubTopicRequest, got 'str'",
              repr(r8.msg))
        r8 = handler.create_sub_topic(
            CreateSubTopicRequest(node_name="ghost", topic_name="t",
                                  callback=lambda d: None))
        check("T8c 未知名逐字", r8.status == ResStatus.Failed
              and r8.msg == "node [ghost] not exists", repr(r8.msg))

        # ---- T9：/publish 守卫链与未知名（DDS-free；_nodes 全程空表，
        # 未知名查表失败不触达发布；真发路径归生命周期 L9）----
        r9 = handler.publish(None)
        check("T9a None 判假逐字",
              r9.status == ResStatus.Failed
              and r9.msg == "msg is not yomk.msgs.PublishRequest, got 'null'",
              repr(r9.msg))
        r9 = handler.publish("str_pkg")
        check("T9b 异类判假逐字",
              r9.status == ResStatus.Failed
              and r9.msg == "msg is not yomk.msgs.PublishRequest, got 'str'",
              repr(r9.msg))
        r9 = handler.publish(
            PublishRequest(node_name="ghost", topic_name="t",
                           data=object()))
        check("T9c 未知名逐字", r9.status == ResStatus.Failed
              and r9.msg == "node [ghost] not exists", repr(r9.msg))

        # ---- T10：/loan 守卫链与未知名（DDS-free；_nodes 全程空表，
        # 未知名查表失败不触达借出；真借路径归生命周期 L10）----
        r10 = handler.loan(None)
        check("T10a None 判假逐字",
              r10.status == ResStatus.Failed
              and r10.msg == "msg is not yomk.msgs.LoanRequest, got 'null'",
              repr(r10.msg))
        r10 = handler.loan("str_pkg")
        check("T10b 异类判假逐字",
              r10.status == ResStatus.Failed
              and r10.msg == "msg is not yomk.msgs.LoanRequest, got 'str'",
              repr(r10.msg))
        r10 = handler.loan(
            LoanRequest(node_name="ghost", topic_name="t"))
        check("T10c 未知名逐字", r10.status == ResStatus.Failed
              and r10.msg == "node [ghost] not exists", repr(r10.msg))

        # ---- T11：/return_loan 守卫链与未知名（DDS-free；_nodes 全程空表，
        # 未知名查表失败不触达归还；真归路径归生命周期 L11）----
        r11 = handler.return_loan(None)
        check("T11a None 判假逐字",
              r11.status == ResStatus.Failed
              and r11.msg == "msg is not yomk.msgs.ReturnLoanRequest, "
                             "got 'null'",
              repr(r11.msg))
        r11 = handler.return_loan("str_pkg")
        check("T11b 异类判假逐字",
              r11.status == ResStatus.Failed
              and r11.msg == "msg is not yomk.msgs.ReturnLoanRequest, "
                             "got 'str'",
              repr(r11.msg))
        r11 = handler.return_loan(
            ReturnLoanRequest(node_name="ghost", topic_name="t",
                              sample=object()))
        check("T11c 未知名逐字", r11.status == ResStatus.Failed
              and r11.msg == "node [ghost] not exists", repr(r11.msg))

        # ---- T12：func_infos 内省 9 端点齐全（DDS-free；对齐 main
        # HandlerContract 的 funcInfos 内省断言）----
        infos = handler.func_infos()
        dds_ep9 = ("/get_version", "/load_cfg", "/create_node", "/delete_node",
                   "/create_pub_topic", "/create_sub_topic", "/publish",
                   "/loan", "/return_loan")
        check("T12 func_infos 内省 9 端点齐全",
              len(infos) == 9 and all(ep in infos for ep in dds_ep9),
              f"len={len(infos)} keys={sorted(infos)}")

        # A.8 补缺：未知端点 → Failed（框架路由拒绝逐字，对齐 main
        # /no_such_endpoint）
        r_a8 = _facade.api_request("/no_such_endpoint", None)
        check("T12a 未知端点 Failed（框架路由拒绝逐字）",
              r_a8.status == ResStatus.Failed
              and r_a8.msg
              == "url parse error: /no_such_endpoint, no service name",
              repr(r_a8.msg))

        # ---- T13：直配串解析白盒矩阵 parse_server_locator（纯函数零绑定；
        # 对齐 main NodeLifecycle 白盒件的 parseServerLocator 段，按本实现
        # 四类逐字错误串固化）----
        items, err = parse_server_locator("192.168.1.10")
        check("T13a 合法单项缺省端口 11811",
              err == "" and items is not None and len(items) == 1
              and items[0].address == "192.168.1.10"
              and items[0].port == 11811, repr((items, err)))
        items, err = parse_server_locator("127.0.0.1:7400")
        check("T13b 合法显式端口",
              err == "" and items[0].address == "127.0.0.1"
              and items[0].port == 7400, repr((items, err)))
        items, err = parse_server_locator("1.2.3.4;5.6.7.8:9000")
        check("T13c 合法多项分号分隔",
              err == "" and len(items) == 2 and items[1].port == 9000,
              repr((items, err)))
        _, err = parse_server_locator("1.2.3.4;")
        check("T13d 空项逐字（尾分号）",
              err == "empty server item in serverLocator [1.2.3.4;]",
              repr(err))
        _, err = parse_server_locator("1.2.3.4;;5.6.7.8")
        check("T13e 空项逐字（连续分号）",
              err == "empty server item in serverLocator [1.2.3.4;;5.6.7.8]",
              repr(err))
        _, err = parse_server_locator(":7400")
        check("T13f 空 ip 逐字",
              err == "empty address in serverLocator item [:7400]", repr(err))
        _, err = parse_server_locator("1.2.3.4:abc")
        check("T13g 非法 port 逐字",
              err == "invalid port in serverLocator item [1.2.3.4:abc]",
              repr(err))
        _, err = parse_server_locator("1.2.3.4:")
        check("T13h 空 port 段归非法 port 逐字",
              err == "invalid port in serverLocator item [1.2.3.4:]",
              repr(err))
        _, err = parse_server_locator("1.2.3.4:0")
        check("T13i port 下界越界逐字",
              err == "port out of range [1,65535] in serverLocator item "
                     "[1.2.3.4:0]",
              repr(err))
        _, err = parse_server_locator("1.2.3.4:65536")
        check("T13j port 上界越界逐字",
              err == "port out of range [1,65535] in serverLocator item "
                     "[1.2.3.4:65536]",
              repr(err))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n服务层测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
