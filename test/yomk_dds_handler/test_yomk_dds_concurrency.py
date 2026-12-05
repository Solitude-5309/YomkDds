#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_yomk_dds_concurrency.py —— YomkDdsHandler 并发安全测试（真 DDS）

对齐 main 分支 TestYomkDdsConcurrency（MC6）的覆盖与断言语义，按 Python 运行时
适配量级（GIL + handler 级 threading.Lock 串行语义下，唯一赢家/计数一致断言等价
成立；loan/discard 交替按绑定缺借出通道语义改记失败计数）。

覆盖：
  C1 并发 create_node 同名（N=8 线程 × R=20 轮）→ 每轮恰 1 eOk、7 eNo
      （handler 级锁序列化 find-then-insert）+ 每轮竞胜节点均可删除（终态一致）；
  C2 并发 create_pub_topic 同名（单节点，M=8 线程 × R=20 轮，每轮唯一 topic）→
      每轮恰 1 eOk、7 eNo（dup 守卫锁内生效）；
  C3 混合并发（T=8 线程 × K=50 轮：每线程唯一 topic 注册 / publish /
      loan / return_loan / version）→ 注册与发布全 eOk、loan/return_loan 全
      Failed（绑定缺通道恒失败语义）、version 全 eOk（只读端点与写并发安全）；
  C4 并发发布+订阅端到端（P=4 发布线程 × K=100 条并发 write 同一 topic，
      值编码 tid*1000+seq 全局唯一）→ received>0 且收到的每条可解码
      （无撕裂/串值）；
  C5 delete_node 与活跃回调竞态（R=3 轮：高频发布流进行中删点）→
      发布线程正常退出、全程无异常无死锁；
  C6 并发 node churn（对齐 main StressConcurrent C2：8 线程 × 15 轮
      各自名 create/delete 交错）→ 全 eOk、结束无残留登记。

真 DDS 说明：本测试创建真实 participant（域 210，对齐 main 的 MC 专用域隔离
惯例，避开域 0 潜在系统级 DDS 干扰）；资源随进程退出由 server().shutdown()
统一回收。

风格：与 test_yomk_dds_handler.py / test_yomk_dds_node_lifecycle.py 同构——
check 函数 + 失败计数，逐用例输出 [PASS]/[FAIL]，退出码 0 = 全部通过。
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
from yomk.msgs.dds import (CreateNodeRequest,          # noqa: E402
                           CreatePubTopicRequest, LoanRequest, PublishRequest,
                           ReturnLoanRequest)
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds.YomkDdsHandler                         # noqa: E402  确保子模块加载
handler_mod = sys.modules["yomk.dds.YomkDdsHandler"]   # noqa: E402  模块对象（import as 会被包属性遮蔽）
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402

# MC 专用域（对齐 main TestYomkDdsConcurrency，与域 0 的生命周期测试隔离）
TEST_DOMAIN = 210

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
    handler = YomkDdsHandler(server().instance())
    try:
        ret = server().srv_ptr(handler).add()
        check("V0 服务注册 srv_ptr.add == 0", ret == 0, str(ret))

        # ---- C1：并发 create_node 同名 → 每轮恰 1 eOk（handler 级锁序列化
        # find-then-insert）；轮间删除竞胜节点重置 ----
        n_threads, r_rounds = 8, 20
        one_winner = 0
        del_ok = 0
        for _ in range(r_rounds):
            go = threading.Event()
            ok_count = [0]
            lk = threading.Lock()

            def _race(go=go, ok_count=ok_count, lk=lk):
                go.wait()
                rp = handler.create_node(
                    CreateNodeRequest(node_name="c1_race_node",
                                      domain_id=TEST_DOMAIN))
                if rp.status == ResStatus.Succeeded:
                    with lk:
                        ok_count[0] += 1

            ths = [threading.Thread(target=_race) for _ in range(n_threads)]
            for t in ths:
                t.start()
            go.set()
            for t in ths:
                t.join()
            if ok_count[0] == 1:
                one_winner += 1
            rp = dds().node("c1_race_node").remove()
            if rp.status == ResStatus.Succeeded:
                del_ok += 1
        check("C1 并发同名 create_node：20 轮每轮恰 1 eOk、7 eNo",
              one_winner == r_rounds, f"one_winner={one_winner}/{r_rounds}")
        check("C1 每轮竞胜节点均可删除（终态一致）",
              del_ok == r_rounds, f"del_ok={del_ok}/{r_rounds}")

        # ---- C2：并发 create_pub_topic 同名 → 每轮恰 1 eOk（dup 守卫锁内
        # 生效）；单节点承载，每轮唯一 topic 名 ----
        rp = handler.create_node(
            CreateNodeRequest(node_name="c2_node", domain_id=TEST_DOMAIN))
        check("C2 建承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        m_threads, r_rounds = 8, 20
        one_winner = 0
        for r in range(r_rounds):
            topic = f"c2_race_{r}"
            go = threading.Event()
            ok_count = [0]
            lk = threading.Lock()

            def _race(go=go, ok_count=ok_count, lk=lk, topic=topic):
                go.wait()
                rp = handler.create_pub_topic(
                    CreatePubTopicRequest(node_name="c2_node",
                                          topic_name=topic,
                                          type=YomkDdsStd.MInt32PubSubType()))
                if rp.status == ResStatus.Succeeded:
                    with lk:
                        ok_count[0] += 1

            ths = [threading.Thread(target=_race) for _ in range(m_threads)]
            for t in ths:
                t.start()
            go.set()
            for t in ths:
                t.join()
            if ok_count[0] == 1:
                one_winner += 1
        check("C2 并发同名 create_pub_topic：20 轮每轮恰 1 eOk、7 eNo",
              one_winner == r_rounds, f"one_winner={one_winner}/{r_rounds}")
        rp = dds().node("c2_node").remove()
        check("C2 删除承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- C3：混合并发（T=8 线程 × K=50 轮：每线程唯一 topic 注册 /
        # publish / loan / return_loan / version）→ 计数终态一致 ----
        rp = handler.create_node(
            CreateNodeRequest(node_name="c3_node", domain_id=TEST_DOMAIN))
        check("C3 建承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        t_threads, k_rounds = 8, 50
        counters = {"reg": 0, "pub": 0, "loan_fail": 0, "rl_fail": 0,
                    "ver": 0}
        lk = threading.Lock()

        def _mixed(tid):
            topic = f"c3_pub_{tid}"
            rp = handler.create_pub_topic(
                CreatePubTopicRequest(node_name="c3_node", topic_name=topic,
                                      type=YomkDdsStd.MInt32PubSubType()))
            with lk:
                if rp.status == ResStatus.Succeeded:
                    counters["reg"] += 1
            for i in range(k_rounds):
                m = YomkDdsStd.MInt32()
                m.data(tid * 1000 + i)
                rp = handler.publish(
                    PublishRequest(node_name="c3_node", topic_name=topic,
                                   data=m))
                with lk:
                    if rp.status == ResStatus.Succeeded:
                        counters["pub"] += 1
                # 绑定缺借出通道：loan/return_loan 恒失败——失败计数须等于
                # 尝试数（语义对齐 main A3 的"各操作计数终态一致"）
                rp = handler.loan(
                    LoanRequest(node_name="c3_node", topic_name=topic))
                with lk:
                    if rp.status == ResStatus.Failed:
                        counters["loan_fail"] += 1
                rp = handler.return_loan(
                    ReturnLoanRequest(node_name="c3_node", topic_name=topic,
                                      sample=object()))
                with lk:
                    if rp.status == ResStatus.Failed:
                        counters["rl_fail"] += 1
                rp = dds().version()
                with lk:
                    if rp.status == ResStatus.Succeeded:
                        counters["ver"] += 1

        ths = [threading.Thread(target=_mixed, args=(t,))
               for t in range(t_threads)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        check("C3 注册计数全 eOk（T 线程各 1）",
              counters["reg"] == t_threads, str(counters))
        check("C3 发布计数全 eOk（T×K）",
              counters["pub"] == t_threads * k_rounds, str(counters))
        check("C3 loan 计数全 Failed（绑定缺通道恒失败）",
              counters["loan_fail"] == t_threads * k_rounds, str(counters))
        check("C3 return_loan 计数全 Failed（绑定缺通道恒失败）",
              counters["rl_fail"] == t_threads * k_rounds, str(counters))
        check("C3 version 只读端点全 eOk（与写并发安全）",
              counters["ver"] == t_threads * k_rounds, str(counters))
        rp = dds().node("c3_node").remove()
        check("C3 删除承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- C4：并发发布+订阅端到端（P=4 发布线程 × K=100 条并发 write
        # 同一 topic，值编码 tid*1000+seq 全局唯一）→ received>0 且全可解码 ----
        rp = handler.create_node(
            CreateNodeRequest(node_name="c4_node", domain_id=TEST_DOMAIN))
        check("C4 建承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        got4 = []
        rp = dds().node("c4_node").topic("c4_topic").type(
            YomkDdsStd.MInt32PubSubType()).sub_cb(
            lambda m: got4.append(m.data())).create_sub()
        check("C4 注册订阅 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("c4_node").topic("c4_topic").type(
            YomkDdsStd.MInt32PubSubType()).create_pub()
        check("C4 注册发布 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        time.sleep(1.0)   # 等发现匹配
        p_threads, k_count = 4, 100

        def _pub(tid):
            for i in range(k_count):
                m = YomkDdsStd.MInt32()
                m.data(tid * 1000 + i)   # 全局唯一可解码值
                handler.publish(
                    PublishRequest(node_name="c4_node", topic_name="c4_topic",
                                   data=m))

        ths = [threading.Thread(target=_pub, args=(t,))
               for t in range(p_threads)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        deadline = time.time() + 5.0
        while (len(got4) < p_threads * k_count and time.time() < deadline):
            time.sleep(0.1)
        decoded = all(0 <= v // 1000 < p_threads and 0 <= v % 1000 < k_count
                      for v in got4)
        check("C4 received > 0 且全可解码（tid∈[0,P)、seq∈[0,K)，无撕裂/串值）",
              len(got4) > 0 and decoded,
              f"received={len(got4)}/{p_threads * k_count}")
        rp = dds().node("c4_node").remove()
        check("C4 删除承载节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- C5：delete_node 与活跃回调竞态（R=3 轮：高频发布流进行中删点）
        # → 发布线程正常退出、全程无异常无死锁 ----
        race_errors = []
        rounds_ok = 0
        for r in range(3):
            rp = handler.create_node(
                CreateNodeRequest(node_name=f"c5_node_{r}",
                                  domain_id=TEST_DOMAIN))
            if rp.status != ResStatus.Succeeded:
                race_errors.append(f"round{r} create: {rp.msg}")
                continue
            rp = dds().node(f"c5_node_{r}").topic("c5_t").type(
                YomkDdsStd.MInt32PubSubType()).create_pub()
            if rp.status != ResStatus.Succeeded:
                race_errors.append(f"round{r} register: {rp.msg}")
                continue
            stop = threading.Event()

            def _flood(stop=stop, r=r):
                # 高频发布流：删点后 publish 命中未知名 eNo，照常发到 stop
                i = 0
                while not stop.is_set():
                    m = YomkDdsStd.MInt32()
                    m.data(i)
                    handler.publish(
                        PublishRequest(node_name=f"c5_node_{r}",
                                       topic_name="c5_t", data=m))
                    i += 1

            th = threading.Thread(target=_flood)
            th.start()
            time.sleep(0.3)   # 发布流活跃窗口
            rp = dds().node(f"c5_node_{r}").remove()
            if rp.status != ResStatus.Succeeded:
                race_errors.append(f"round{r} remove: {rp.msg}")
            stop.set()
            th.join(timeout=5.0)
            if th.is_alive():
                race_errors.append(f"round{r} flood thread hung（死锁）")
            if rp.status == ResStatus.Succeeded and not th.is_alive():
                rounds_ok += 1
        check("C5 活跃发布流中删点 3 轮：无死锁无异常、删点全 eOk",
              rounds_ok == 3 and not race_errors, str(race_errors))

        # ---- C6：并发 node churn（对齐 main StressConcurrent C2：多线程各自
        # 名 create/delete 交错 churn）→ 每线程每轮 create/delete 全 eOk、
        # 结束无残留登记 ----
        c6_threads, c6_rounds = 8, 15
        churn_errors = []
        barrier = threading.Barrier(c6_threads)

        def _churn(idx):
            barrier.wait()
            for r in range(c6_rounds):
                name = f"c6_churn_{idx}_{r}"
                rp = handler.create_node(
                    CreateNodeRequest(node_name=name, domain_id=TEST_DOMAIN))
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} create: {rp.msg}")
                    continue
                rp = dds().node(name).remove()
                if rp.status != ResStatus.Succeeded:
                    churn_errors.append(f"{name} delete: {rp.msg}")

        ths = [threading.Thread(target=_churn, args=(i,))
               for i in range(c6_threads)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        residue = [k for k in handler._nodes if k.startswith("c6_churn_")]
        check("C6 并发 churn 8 线程×15 轮：create/delete 全 eOk、无残留",
              not churn_errors and not residue,
              f"err={churn_errors[:3]} residue={residue}")

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\n并发安全测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
