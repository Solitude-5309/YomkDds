#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_stress_concurrent.py —— YomkDdsHandler 并发压力测试（真 DDS，
轻量版，分类对齐 main 分支 TestYomkDdsStressConcurrent）

覆盖维度与断言语义对齐 main（MC8-C 三段），按 Python 运行时适配量级
（解释器吞吐远低于 C++，10 万 op 缩减为数千 op）；loan/discard 交替按绑定
缺借出通道语义改记失败计数（能力边界）。资源三键 Threads/fd/RSS 全部断言
（对齐 main off 模式容差形态：Threads<=base+2、fd<=base+5、
RSS<=base+max(32MB, base×0.5)）。

覆盖：
  SC1 并发持续发布（对齐 main C1：N 线程 10 万并发 loan/publish/discard，
      本实现 loan 能力边界改 publish 形态）：单节点预注册 8 topic
      （实体有界），N=8 发布线程各绑一个 topic 并发 write × K=400 条 →
      全部 Succeeded、无崩溃 + 终态三键有界（writer-only 无 matched reader，
      RELIABLE 样本 vacuously ack 即时释放）；
  SC2 并发 node churn（对齐 main C2：N 线程各自 churn 自名 node，
      自 test_yomk_dds_concurrency C6 段迁入扩展）：warmup 每线程并行 1 轮
      churn 使工厂进入稳态取 post-warmup 基线（对齐 main C2 形态）后
      8 线程 × 15 轮 [create_node → register pub+sub → loan×3（绑定缺
      通道全 Failed）→ publish×3 → delete_node] → 全 Succeeded、无残留登记
      + 终态三键回落基线容差内（无单调增长）；
  SC3 并发发布+活跃回调 at volume（对齐 main C3：P 线程发布 + 收流解码）：
      P=4 发布线程持续发 MInt32（值编码 tid*1000000+seq，可解码）给
      预注册 subscriber → received>0、invalid==0（高量下借出缓冲无撕裂/
      串值）+ 终态三键有界（抗抖动：不断言精确投递计数）。

真 DDS 说明：本测试创建真实 participant（域 212，对齐 main
TestYomkDdsStressConcurrent 专用域，与串行压力域 211 隔离）；资源随进程
退出由 server().shutdown() 统一回收。

风格：与 test_yomk_dds_stress_serial.py 同构——check 函数 + 失败计数，
逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
"""

import os
import sys
import threading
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

# MC 专用域（对齐 main TestYomkDdsStressConcurrent 域 212，与串行域 211 隔离）
TEST_DOMAIN = 212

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
    # RSS 容差（对齐 main off 模式紧界）：base + max(32MB, base×0.5)
    return max(32 * 1024, base_kb // 2)


def check_bounded(tag, base, end):
    # 三键有界断言（对齐 main off 模式：Threads<=base+2/fd<=base+5/
    # RSS<=base+max(32MB, base×0.5)）
    check(f"{tag} Threads 有界（无线程泄漏）",
          end["threads"] <= base["threads"] + 2,
          f"{base['threads']} -> {end['threads']}")
    check(f"{tag} fd 有界（无句柄泄漏）",
          end["fds"] <= base["fds"] + 5,
          f"{base['fds']} -> {end['fds']}")
    check(f"{tag} RSS 有界（无内存无界增长；容差 max(32MB, 基线×0.5)）",
          end["rss_kb"] <= base["rss_kb"] + rss_tolerance_kb(base["rss_kb"]),
          f"{base['rss_kb']} -> {end['rss_kb']} kB")


def main():
    server().async_thread(1).init()
    handler = YomkDdsHandler(server().instance())
    try:
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- SC1：并发持续发布（对齐 main C1；loan 能力边界改 publish
        # 形态；单节点预注册 8 topic，N 线程各绑一 topic 并发 write）----
        base1 = resource_snapshot()
        rp = dds().node("sc1_node").domain(TEST_DOMAIN).create()
        check("SC1 建承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        reg_errs = []
        for i in range(8):
            rp = dds().node("sc1_node").topic(f"sc1_t{i}").type(
                YomkDdsStd.MInt32PubSubType()).create_pub()
            if rp.status != ResStatus.Succeeded:
                reg_errs.append(f"t{i}: {rp.msg}")
        check("SC1 预注册 8 topic 全 Succeeded（实体有界）",
              not reg_errs, str(reg_errs[:3]))
        k_sc1 = 400
        sc1_errs = []
        barrier1 = threading.Barrier(8)

        def _pub1(idx):
            barrier1.wait()
            for v in range(k_sc1):
                m = YomkDdsStd.MInt32()
                m.data(v)
                rp = dds().node("sc1_node").topic(
                    f"sc1_t{idx}").data(m).publish()
                if rp.status != ResStatus.Succeeded:
                    sc1_errs.append(f"t{idx} seq{v}: {rp.msg}")

        ths1 = [threading.Thread(target=_pub1, args=(i,))
                for i in range(8)]
        for t in ths1:
            t.start()
        for t in ths1:
            t.join()
        check(f"SC1 8 线程×{k_sc1} 条并发 publish 全 Succeeded（无崩溃；"
              "main 形态 loan/publish/discard 10 万 op，loan 能力边界改 "
              "publish 形态）",
              not sc1_errs, str(sc1_errs[:3]))
        rp = dds().node("sc1_node").remove()
        check("SC1 删除承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        end1 = resource_snapshot()
        print(f"[INFO] SC1 资源：基线 {base1} → 终态 {end1}")
        check_bounded("SC1", base1, end1)

        # ---- SC2：并发 node churn（对齐 main C2；自 concurrency C6 迁入
        # 扩展：每轮 loan×3 全 Failed 计数 + publish×3）----
        sc2_threads = 8
        churn_errors = []
        loan_fail_total = [0]   # loan 恒 Failed 计数（绑定缺通道语义）

        def _churn(idx, rounds, prefix, sync=True):
            if sync:
                barrier2.wait()
            for r in range(rounds):
                name = f"{prefix}{idx}_{r}"
                rp = handler.create_node(
                    CreateNodeRequest(node_name=name, domain_id=TEST_DOMAIN))
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} create: {rp.msg}")
                    continue
                rp = dds().node(name).topic("sc2_t").type(
                    YomkDdsStd.MInt32PubSubType()).sub_cb(
                    lambda m: None).create_sub()
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} sub: {rp.msg}")
                rp = dds().node(name).topic("sc2_t").type(
                    YomkDdsStd.MInt32PubSubType()).create_pub()
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} pub: {rp.msg}")
                # 每轮 loan 3 次（绑定缺借出通道 → 全 Failed 逐字，能力边界）
                for _ in range(3):
                    rl = dds().node(name).topic("sc2_t").loan()
                    if rl is None:
                        loan_fail_total[0] += 1
                for v in range(3):
                    m = YomkDdsStd.MInt32()
                    m.data(v)
                    rp = dds().node(name).topic("sc2_t").data(m).publish()
                    if rp.status != ResStatus.Succeeded:
                        churn_errors.append(f"{name} publish: {rp.msg}")
                rp = dds().node(name).remove()
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} delete: {rp.msg}")

        # warmup：每线程并行 1 轮 churn 使 FastDDS 工厂进入稳态，再取基线
        # （对齐 main C2 post-warmup baseline：首个 churn 批次的一次性内存池/
        # 发现库分配不计入正式段 delta，RSS 只反映"无单调增长"信号）
        _warm = [threading.Thread(target=_churn,
                                  args=(i, 1, "sc2_warm_", False))
                 for i in range(sc2_threads)]
        for t in _warm:
            t.start()
        for t in _warm:
            t.join()
        time.sleep(1.0)   # 等 warmup teardown 释放
        base2 = resource_snapshot()
        print(f"[INFO] SC2 基线(post-warmup {sc2_threads}×1 轮) {base2}")

        # 清零 warmup 计数，正式并发 churn
        sc2_rounds = 15
        churn_errors.clear()
        loan_fail_total[0] = 0
        barrier2 = threading.Barrier(sc2_threads)
        ths2 = [threading.Thread(target=_churn,
                                 args=(i, sc2_rounds, "sc2_churn_"))
                for i in range(sc2_threads)]
        for t in ths2:
            t.start()
        for t in ths2:
            t.join()
        time.sleep(2.0)   # 等并发 teardown 异步释放 fd/线程/内存
        residue = [k for k in handler._nodes
                   if k.startswith(("sc2_churn_", "sc2_warm_"))]
        check(f"SC2 并发 churn {sc2_threads} 线程×{sc2_rounds} 轮："
              "create/register/publish/delete 全 Succeeded、无残留",
              not churn_errors and not residue,
              f"err={churn_errors[:3]} residue={residue}")
        check(f"SC2 churn 内 loan {sc2_threads * sc2_rounds * 3} 次 → "
              "全 None（绑定缺借出通道，判空回退语义；main 形态 loan 池"
              "不耗尽，能力边界）",
              loan_fail_total[0] == sc2_threads * sc2_rounds * 3,
              f"loan_none={loan_fail_total[0]}")
        end2 = resource_snapshot()
        print(f"[INFO] SC2 资源：基线 {base2} → 终态 {end2}")
        check_bounded("SC2", base2, end2)

        # ---- SC3：并发发布+活跃回调 at volume（对齐 main C3：P 线程发布 +
        # 收流解码 + 三键有界；抗抖动不断言精确投递计数）----
        base3 = resource_snapshot()
        rp = dds().node("sc3_node").domain(TEST_DOMAIN).create()
        check("SC3 建承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        got_sc3 = []
        invalid3 = [0]   # 解码失败计数（tid 越界/负值 = 撕裂或串值）
        p_threads, k_sc3 = 4, 400
        lock3 = threading.Lock()

        def _cb3(m):
            d = m.data()
            tid, seq = d // 1000000, d % 1000000
            if not (0 <= tid < p_threads and 0 <= seq < k_sc3):
                with lock3:
                    invalid3[0] += 1
            with lock3:
                got_sc3.append(d)

        rp = dds().node("sc3_node").topic("sc3_t").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(_cb3).create_sub()
        check("SC3 注册订阅 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("sc3_node").topic("sc3_t").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("SC3 注册发布 Succeeded/ok（4 线程共用同一 writer）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        time.sleep(1.0)   # 等发现匹配
        sc3_errs = []
        barrier3 = threading.Barrier(p_threads)

        def _pub3(idx):
            barrier3.wait()
            for seq in range(k_sc3):
                m = YomkDdsStd.MInt32()
                m.data(idx * 1000000 + seq)
                rp = dds().node("sc3_node").topic("sc3_t").data(m).publish()
                if rp.status != ResStatus.Succeeded:
                    sc3_errs.append(f"t{idx} seq{seq}: {rp.msg}")

        ths3 = [threading.Thread(target=_pub3, args=(i,))
                for i in range(p_threads)]
        for t in ths3:
            t.start()
        for t in ths3:
            t.join()
        deadline3 = time.time() + 5.0
        while (len(got_sc3) < p_threads * k_sc3 and time.time() < deadline3):
            time.sleep(0.1)
        check(f"SC3 {p_threads} 线程×{k_sc3} 条并发 publish 全 Succeeded",
              not sc3_errs, str(sc3_errs[:3]))
        check("SC3 received>0（活跃回调 at volume 收流）",
              len(got_sc3) > 0, f"received={len(got_sc3)}")
        check("SC3 invalid==0（tid∈[0,P)、seq∈[0,K) 全可解码，无撕裂/串值）",
              invalid3[0] == 0, f"invalid={invalid3[0]}")
        rp = dds().node("sc3_node").remove()
        check("SC3 删除承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        end3 = resource_snapshot()
        print(f"[INFO] SC3 资源：基线 {base3} → 终态 {end3}")
        check_bounded("SC3", base3, end3)

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n并发压力测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
