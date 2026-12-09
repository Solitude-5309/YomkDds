# -*- coding: utf-8 -*-
"""类型边界测试（分类对齐 main 分支 TestYomkDdsTypes）。

覆盖（编号沿用既有调研映射；L13/L19 自节点生命周期测试迁入，归属本文件）：
  TA1 pub 侧类型冲突（服务层形态，对齐 main A1：sub 先占用 shared_t(MInt32)
      → pub 后注册异类型(MString) → Failed 逐字；callback 必填语义差异告知：
      main callback 可空，本实现 A1 sub 带空回调 lambda 不影响冲突断言本身）；
  TA2 pub 侧复用分支端到端（服务层形态，对齐 main A2：sub 先建 reuse_t
      (MInt32) → pub 复用同类型注册成功 → 5×100ms 发布 MInt32(777) 全部
      Succeeded → received>0 且 lastValue==777 通用 take() 交付）；
  TB1 多类型边界 payload 端到端六代表类型（自 L13 迁入，对齐 main Part B
      模板边界值集：MFloat32/MFloat64 NaN/±Inf/极值、MInt64 极值、MBool、
      MString 空/UTF-8/emoji/超长、MByteArray 空/边界字节 → 同节点本地回环
      透传无损坏，浮点 IEEE 等值容差比较）；
  TB2 类型全集补全（自 L19 迁入，超越 main 六代表：余下 10 个标量边界值
      + Array 族代表 MFloat32Array/MInt16Array 端到端；MInt8 绑定实测 char
      通道映射按实测期望值对齐；Seq 与 MultiArray 的 data 为 loanable
      sequence，绑定缺写入通道不做端到端，差异告知）。
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))) + "/src")

from yomk.server import server, _facade                # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import (CreateNodeRequest, CreatePubTopicRequest,  # noqa: E402
                           CreateSubTopicRequest, PublishRequest)
from yomk.msgs import String                           # noqa: E402  delete_node 载荷
from yomk.url.dds import (CREATE_NODE, CREATE_PUB_TOPIC, CREATE_SUB_TOPIC,  # noqa: E402
                          PUBLISH, DELETE_NODE)
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402  idl/std_msgs.idl 生成的类型模块
import fastdds                                         # noqa: E402  确保绑定就绪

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

        # ---- TA1：pub 侧类型冲突（服务层形态，对齐 main A1；callback 必填
        # 语义差异告知：main callback 可空收流，本实现 builder 判假 Invalid，
        # A1 sub 带空回调 lambda 即可，不影响冲突断言本身）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="ta_node", domain_id=200))
        check("TA1 创建 ta_node(domain 200) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="ta_node", topic_name="shared_t",
                type=YomkDdsStd.MInt32PubSubType(), callback=lambda d: None))
        check("TA1 sub 先占用 shared_t(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="ta_node", topic_name="shared_t",
                type=YomkDdsStd.MStringPubSubType()))
        check("TA1 pub 侧类型冲突 Failed 逐字（MInt32≠MString）",
              rp.status == ResStatus.Failed
              and rp.msg == "createPubTopic [shared_t] failed on node [ta_node]",
              repr(rp.msg))
        rp = _facade.api_request(DELETE_NODE, String(value="ta_node"))
        check("TA1 删除 ta_node Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- TA2：pub 侧复用分支端到端（服务层形态，对齐 main A2）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="tb_node", domain_id=200))
        check("TA2 创建 tb_node(domain 200) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        got_a2 = []

        def _a2_cb(m):
            got_a2.append(m.data())

        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="tb_node", topic_name="reuse_t",
                type=YomkDdsStd.MInt32PubSubType(), callback=_a2_cb))
        check("TA2 sub 先建 reuse_t(MInt32) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="tb_node", topic_name="reuse_t",
                type=YomkDdsStd.MInt32PubSubType()))
        check("TA2 pub 侧复用同类型 Succeeded/ok（getOrCreateTopic 复用 + "
              "register_type 重复 PRECONDITION_NOT_MET → Succeeded）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t2
        _t2.sleep(1.5)   # 等发现匹配（main 同款 1500ms）
        pub_ok = 0
        rp = None
        for _i in range(5):
            m = YomkDdsStd.MInt32()
            m.data(777)
            rp = _facade.api_request(
                PUBLISH, PublishRequest(
                    node_name="tb_node", topic_name="reuse_t", data=m))
            if rp.status == ResStatus.Succeeded and rp.msg == "ok":
                pub_ok += 1
            _t2.sleep(0.1)
        check("TA2 publish 5 条 MInt32(777) → 全部 Succeeded",
              pub_ok == 5, f"pub_ok={pub_ok} last={rp}")
        _t2.sleep(1.5)   # 等投递（main 同款 1500ms）
        check("TA2 复用 topic pub→sub 连通（received>0 且 lastValue==777，"
              "走通用 take() 交付）",
              len(got_a2) > 0 and got_a2[-1] == 777,
              f"received={len(got_a2)} last={got_a2[-1] if got_a2 else None}")
        rp = _facade.api_request(DELETE_NODE, String(value="tb_node"))
        check("TA2 删除 tb_node Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- TB1：多类型边界 payload 端到端六代表（自 L13 迁入，对齐 main
        # Part B 模板边界值集；同节点本地回环透传无损坏）----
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

        rp = dds().node("tp_node").domain(0).create()
        check("TB1 建点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        cases_b1 = [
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
        got_b1 = {name: [] for name, _, _ in cases_b1}

        def _to_cmp(name, v):
            # MByteArray 读回为 uint8_t_vector（SWIG proxy），统一转 bytes 比较
            return bytes(v) if name == "MByteArray" else v

        for name, values, _tol in cases_b1:
            tps = getattr(YomkDdsStd, name + "PubSubType")()
            rp = dds().node("tp_node").topic("tp_" + name).type(tps).sub_cb(
                lambda m, n=name: got_b1[n].append(
                    _to_cmp(n, m.data()))).create_sub()
            check(f"TB1 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok",
                  str(rp))
            rp = dds().node("tp_node").topic("tp_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"TB1 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok",
                  str(rp))
        import time as _t3
        _t3.sleep(1.0)   # 六 topic 一次性等发现匹配
        send_ok = True
        for name, values, _tol in cases_b1:
            for v in values:
                m = getattr(YomkDdsStd, name)()
                m.data(v)
                rp = dds().node("tp_node").topic(
                    "tp_" + name).data(m).publish()
                if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                    send_ok = False
        check("TB1 六类型逐条发布 Succeeded/ok", send_ok, str(rp))
        deadline = _t3.time() + 5.0
        expect_total = sum(len(vs) for _, vs, _ in cases_b1)
        while (sum(len(g) for g in got_b1.values()) < expect_total
               and _t3.time() < deadline):
            _t3.sleep(0.1)
        for name, values, tol in cases_b1:
            recv = got_b1[name]
            sent = [_to_cmp(name, v) for v in values]
            if name.startswith("MFloat"):
                ok = len(recv) == len(values) and all(
                    any(_fmatch(r, s, tol) for s in sent) for r in recv)
            else:
                ok = len(recv) == len(values) and all(r in sent for r in recv)
            check(f"TB1 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv}" if not ok else "")

        # ---- TB2：类型全集补全（自 L19 迁入；余下 10 个标量 + Array 族代表
        # 端到端；Seq 与 MultiArray 的 data 为 loanable sequence，绑定缺写入
        # 通道（length 赋值不分配 buffer、下标写触发底层 out_of_range 直接
        # abort 进程），不做端到端，差异告知）----
        rp = dds().node("type_node").domain(0).create()
        check("TB2 建点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        cases_b2 = [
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
        mangle_b2 = {"MInt8": {-128: "\udc80", 127: "\x7f"}}
        got_b2 = {name: [] for name, _ in cases_b2}
        for name, _values in cases_b2:
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).sub_cb(
                lambda m, n=name: got_b2[n].append(m.data())).create_sub()
            check(f"TB2 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"TB2 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        # Array 族代表（固定尺寸数组消息，data(list) 整体写入）
        array_cases_b2 = [
            ("MFloat32Array", [1.5, 2.5, 3.5], 1e-5),
            ("MInt16Array", [-32768, 0, 32767], None),
        ]
        got_b2a = {name: [] for name, _, _ in array_cases_b2}
        for name, _values, _tol in array_cases_b2:
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).sub_cb(
                lambda m, n=name: got_b2a[n].append(
                    list(m.data()))).create_sub()
            check(f"TB2 {name} sub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
            rp = dds().node("type_node").topic("tt_" + name).type(
                getattr(YomkDdsStd, name + "PubSubType")()).create_pub()
            check(f"TB2 {name} pub 注册 Succeeded/ok",
                  rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        import time as _t4
        _t4.sleep(1.0)   # 12 topic 一次性等发现匹配
        send_ok_b2 = True
        rp_b2 = None
        for name, values in cases_b2:
            for v in values:
                m = getattr(YomkDdsStd, name)()
                m.data(v)
                rp_b2 = dds().node("type_node").topic(
                    "tt_" + name).data(m).publish()
                if not (rp_b2.status == ResStatus.Succeeded
                        and rp_b2.msg == "ok"):
                    send_ok_b2 = False
        for name, values, _tol in array_cases_b2:
            m = getattr(YomkDdsStd, name)()
            m.data(values)
            rp_b2 = dds().node("type_node").topic(
                "tt_" + name).data(m).publish()
            if not (rp_b2.status == ResStatus.Succeeded and rp_b2.msg == "ok"):
                send_ok_b2 = False
        check("TB2 全类型逐条发布 Succeeded/ok", send_ok_b2, str(rp_b2))
        deadline_b2 = _t4.time() + 5.0
        expect_total_b2 = (sum(len(v) for _, v in cases_b2)
                           + sum(len(v) for _, v, _ in array_cases_b2))
        while (sum(len(g) for g in list(got_b2.values()) + list(got_b2a.values()))
               < expect_total_b2 and _t4.time() < deadline_b2):
            _t4.sleep(0.1)
        for name, values in cases_b2:
            recv = got_b2[name]
            sent = ([mangle_b2[name][v] for v in values]
                    if name in mangle_b2 else values)
            ok = len(recv) == len(values) and all(r in sent for r in recv)
            check(f"TB2 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv} sent={sent}" if not ok else "")
        for name, values, tol in array_cases_b2:
            recv = got_b2a[name]
            if name.startswith("MFloat"):
                ok = (len(recv) == 1 and len(recv[0]) == len(values)
                      and all(_fmatch(r, s, tol)
                              for r, s in zip(recv[0], values)))
            else:
                ok = len(recv) == 1 and list(recv[0]) == values
            check(f"TB2 {name} 透传无损坏（收齐且逐值匹配）", ok,
                  f"recv={recv}" if not ok else "")
        rp = dds().node("type_node").remove()
        check("TB2 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("tp_node").remove()
        check("TB1 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n类型边界测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
