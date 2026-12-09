#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_stress_serial.py —— YomkDdsHandler 串行压力/soak 测试（真 DDS，
轻量版，分类对齐 main 分支 TestYomkDdsStressSerial）

覆盖维度与断言语义对齐 main（MC7-S），按 Python 运行时适配量级（解释器吞吐
远低于 C++，轮次/条数缩减）；loan/discard 交替按绑定缺借出通道语义略去。
资源三键 Threads/fd/RSS 全部断言（对齐 main off 模式容差形态：Threads<=base+2、
fd<=base+5、RSS<=base+max(32MB, base×0.5)——RSS delta 是"无内存无界增长"的
有效粗信号，32MB 地板覆盖 Python 堆管理不即时还 OS 的波动）。

覆盖：
  S1 node 生命周期 churn × 30 轮（warmup 3 轮进稳态后快照基线）：
      [create_node → register 1 pub(MInt32)+1 sub(回调计数) → publish×5 →
      delete_node] 循 环；断言每轮全 Succeeded、终态 Threads/fd/RSS 回落基线容差内
      （每轮销毁全部实体，资源回收是核心证明）；
  S2 持续 publish × 2000 条（持久节点 writer-only 预注册 1 topic）：
      early 窗口（前 500 条）与 late 窗口（后 500 条）计时，吞吐 late >=
      early×0.5（无严重退化）、主环无崩溃（RSS 仅信息记录不硬断言，
      对齐 main S2 同款）；
  S3 实体增长 + 完整回收：单节点注册 K=60 unique pub + K sub（共 120 实体，
      快照资源随增长），publish 抽查后 delete_node，断言 Threads/fd/RSS 回落
      注册前基线容差内 + 同名重建并再注册成功（~FastDDSNode 完整回收的
      功能证明）。

真 DDS 说明：本测试创建真实 participant（域 211，对齐 main MC7-serial 专用域
隔离惯例）；资源随进程退出由 server().shutdown() 统一回收。

风格：与 test_yomk_dds_handler_contract.py / test_yomk_dds_node_lifecycle.py 同构——
check 函数 + 失败计数，逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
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

from yomk.server import server                         # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import CreateNodeRequest            # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
handler_mod = sys.modules["yomk.dds.YomkDdsHandler"]   # noqa: E402  模块对象（import as 会被包属性遮蔽）
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402

# MC 专用域（对齐 main TestYomkDdsStressSerial 域 211，与并发压力域 212 隔离）
TEST_DOMAIN = 211

FAILURES = []


def check(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    line = f"[{tag}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    if not ok:
        FAILURES.append(name)


def resource_snapshot():
    # Linux /proc 零依赖资源采样器（对齐 main 的采样维度）：VmRSS(kB)/
    # Threads/fd 计数
    rss_kb = threads = 0
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                rss_kb = int(line.split()[1])
            elif line.startswith("Threads:"):
                threads = int(line.split()[1])
    fds = len(os.listdir("/proc/self/fd"))
    return {"rss_kb": rss_kb, "threads": threads, "fds": fds}


def rss_tolerance_kb(base_kb):
    # RSS 容差（对齐 main off 模式紧界）：base + max(32MB, base×0.5)——
    # RSS delta 是"无内存无界增长"的有效粗信号，32MB 地板覆盖 Python 堆
    # 管理不即时还 OS 的波动
    return max(32 * 1024, base_kb // 2)


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    try:
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- S1：node 生命周期 churn × 30 轮（每轮销毁全部实体 → 对 DDS
        # 历史 QoS 免疫，资源回收是核心证明）----
        cycles = 30
        warmup = 3

        def _churn_once(seq):
            # [create → register pub+sub → publish×5 → delete] 一轮，全 Succeeded
            node = f"s1_node_{seq}"
            rp = dds().node(node).domain(TEST_DOMAIN).create()
            if rp.status != ResStatus.Succeeded:
                return f"create: {rp.msg}"
            got = []
            rp = dds().node(node).topic("s1_t").type(
                YomkDdsStd.MInt32PubSubType()).sub_cb(
                lambda m: got.append(m.data())).create_sub()
            if rp.status != ResStatus.Succeeded:
                return f"sub: {rp.msg}"
            rp = dds().node(node).topic("s1_t").type(
                YomkDdsStd.MInt32PubSubType()).create_pub()
            if rp.status != ResStatus.Succeeded:
                return f"pub: {rp.msg}"
            for v in range(5):
                m = YomkDdsStd.MInt32()
                m.data(v)
                rp = dds().node(node).topic("s1_t").data(m).publish()
                if rp.status != ResStatus.Succeeded:
                    return f"publish: {rp.msg}"
            rp = dds().node(node).remove()
            if rp.status != ResStatus.Succeeded:
                return f"delete: {rp.msg}"
            return ""

        for i in range(warmup):   # warmup 进入稳态（绑定内部惰性初始化等）
            err = _churn_once(f"w{i}")
            check(f"S1 warmup 第 {i} 轮全 Succeeded", err == "", err)
        base1 = resource_snapshot()
        churn_errs = []
        for i in range(cycles):
            err = _churn_once(str(i))
            if err:
                churn_errs.append(f"cycle{i}: {err}")
        check(f"S1 churn {cycles} 轮全 Succeeded（create/register/publish/delete）",
              not churn_errs, str(churn_errs[:3]))
        end1 = resource_snapshot()
        print(f"[INFO] S1 资源：基线 {base1} → 终态 {end1}")
        check("S1 终态 Threads 回落基线容差内（无线程泄漏）",
              end1["threads"] <= base1["threads"] + 2,
              f"{base1['threads']} -> {end1['threads']}")
        check("S1 终态 fd 回落基线容差内（无句柄泄漏）",
              end1["fds"] <= base1["fds"] + 5,
              f"{base1['fds']} -> {end1['fds']}")
        check("S1 RSS 回落基线容差内（create/teardown 无单调增长；"
              "容差 max(32MB, 基线×0.5) 对齐 main off 模式）",
              end1["rss_kb"]
              <= base1["rss_kb"] + rss_tolerance_kb(base1["rss_kb"]),
              f"{base1['rss_kb']} -> {end1['rss_kb']} kB")

        # ---- S2：持续 publish × 2000 条（持久节点 writer-only，吞吐不严重
        # 退化；loan/discard 交替按绑定缺借出通道语义略去）----
        rp = dds().node("s2_node").domain(TEST_DOMAIN).create()
        check("S2 建持久节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("s2_node").topic("s2_t").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("S2 注册发布主题 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        total = 2000
        warm = 500
        early_late = 500

        def _bulk(n):
            t0 = time.perf_counter()
            for v in range(n):
                m = YomkDdsStd.MInt32()
                m.data(v)
                rp = dds().node("s2_node").topic("s2_t").data(m).publish()
                if rp.status != ResStatus.Succeeded:
                    return None, f"publish 失败: {rp.msg}"
            return (n / (time.perf_counter() - t0)), ""

        _bulk(warm)   # 预热（解释器/JIT 路径稳定）
        early_rate, err = _bulk(early_late)
        _bulk(total - warm - 2 * early_late)   # bulk 中段
        late_rate, err2 = _bulk(early_late)
        check("S2 持续 publish 2000 条主环无失败",
              err == "" and err2 == "", err or err2)
        check("S2 吞吐 late >= early×0.5（无严重退化）",
              early_rate > 0 and late_rate >= early_rate * 0.5,
              f"early={early_rate:.0f} ops/s late={late_rate:.0f} ops/s")
        rp = dds().node("s2_node").remove()
        check("S2 删除持久节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- S3：实体增长 + 完整回收（K unique pub + K sub → delete →
        # Threads/fd 回落 + 同名重建再注册成功）----
        k_entities = 60
        base3 = resource_snapshot()
        rp = dds().node("s3_node").domain(TEST_DOMAIN).create()
        check("S3 建节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        reg_errs = []
        for i in range(k_entities):
            topic = f"s3_pub_{i}"
            rp = dds().node("s3_node").topic(topic).type(
                YomkDdsStd.MInt32PubSubType()).create_pub()
            if rp.status != ResStatus.Succeeded:
                reg_errs.append(f"pub{i}: {rp.msg}")
            rp = dds().node("s3_node").topic(f"s3_sub_{i}").type(
                YomkDdsStd.MInt32PubSubType()).sub_cb(
                lambda m: None).create_sub()
            if rp.status != ResStatus.Succeeded:
                reg_errs.append(f"sub{i}: {rp.msg}")
        check(f"S3 注册 {k_entities}×2 实体全 Succeeded",
              not reg_errs, str(reg_errs[:3]))
        grown3 = resource_snapshot()
        print(f"[INFO] S3 资源：基线 {base3} → 注册 {k_entities}×2 实体后 "
              f"{grown3}")
        m3 = YomkDdsStd.MInt32()
        m3.data(7)
        rp = dds().node("s3_node").topic("s3_pub_0").data(m3).publish()
        check("S3 注册后发布抽查 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("s3_node").remove()
        check("S3 删除节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        end3 = resource_snapshot()
        print(f"[INFO] S3 资源：删除回收后 {end3}")
        check("S3 回收后 Threads 回落基线容差内（无线程泄漏）",
              end3["threads"] <= base3["threads"] + 2,
              f"{base3['threads']} -> {end3['threads']}")
        check("S3 回收后 fd 回落基线容差内（无句柄泄漏）",
              end3["fds"] <= base3["fds"] + 5,
              f"{base3['fds']} -> {end3['fds']}")
        check("S3 RSS 回落基线容差内（实体注册回收无单调增长；"
              "容差 max(32MB, 基线×0.5) 对齐 main off 模式）",
              end3["rss_kb"]
              <= base3["rss_kb"] + rss_tolerance_kb(base3["rss_kb"]),
              f"{base3['rss_kb']} -> {end3['rss_kb']} kB")
        # 功能回收证明：同名重建 + 再注册成功
        rp = dds().node("s3_node").domain(TEST_DOMAIN).create()
        check("S3 同名重建 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("s3_node").topic("s3_pub_0").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("S3 重建后再注册同名主题 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("s3_node").remove()
        check("S3 清理 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n压力/soak 测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
