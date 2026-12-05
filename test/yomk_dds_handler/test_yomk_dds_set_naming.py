# -*- coding: utf-8 -*-
"""set_name 类型名直改匹配矩阵测试（分类对齐 main 分支 TestYomkDdsSetNaming）。

覆盖（编号沿用既有调研映射）：
  S1 对称改名正验证（对齐 main S1）：pub/sub 两端 MStringPubSubType 均
      set_name(kRosTypeName="std_msgs::msg::dds_::String_") 后注册，端到端
      收流 (0,5]（改名即通）+ topic 类型名直读回新名（main 经 debug 节点
      topicInfo 读回，本实现无 debug 端点，get_type_name() 直读回等价替换）；
  S2 不对称改名矩阵（对齐 main S2，实测固化）：仅 pub 端 set_name 新名、
      sub 端保持原名，同主题对跑 → 收 >0——两端 Fast DDS 3.x 均携带
      TypeInformation，EDP 按 tid/TypeObject 兼容性匹配而 tid 与名字无关
      （set_name 改名在 Fast DDS 内部对跑不隔离）；
  S3 基线探针（对齐 main S3 设施自检语义）：无改名对跑窗口收流 ≥1（验证
      S1/S2 结论非域配置假象；main 的 Log Info + dup2 fd 级 stdout/stderr
      捕获探针属 C++ 设施，Python 无对等设施，收流自检语义保留、日志捕获
      差异告知）。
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

# ROS2 约定类型名（std_msgs/msg/String 的 DDS 字面量形态，main kRosTypeName 逐字）
K_ROS_TYPE_NAME = "std_msgs::msg::dds_::String_"
# S1 对称段/S3 基线段共用主题（main 逐字）
SN_TOPIC = "/chatter_naming"
# S2 不对称段主题（main 逐字）
SN_TOPIC_MISMATCH = "/chatter_mismatch"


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

        # ---- S1：对称改名正验证（对齐 main S1；域 205）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="setname_pub",
                                           domain_id=205))
        check("S1 创建 setname_pub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="setname_sub",
                                           domain_id=205))
        check("S1 创建 setname_sub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # pub 端：类型对象构造后、注册前 set_name（main 同款时序）
        pub_type = YomkDdsStd.MStringPubSubType()
        pub_type.set_name(K_ROS_TYPE_NAME)
        check("S1 pub 端 set_name(新名) 读回一致",
              pub_type.get_name() == K_ROS_TYPE_NAME,
              repr(pub_type.get_name()))
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="setname_pub", topic_name=SN_TOPIC, type=pub_type))
        check("S1 pub 端 set_name(新名) + create_pub_topic Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        got_s1 = []
        sub_type = YomkDdsStd.MStringPubSubType()
        sub_type.set_name(K_ROS_TYPE_NAME)
        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="setname_sub", topic_name=SN_TOPIC, type=sub_type,
                callback=lambda m: got_s1.append(m.data())))
        check("S1 sub 端同名 set_name + create_sub_topic Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        import time as _t1
        _t1.sleep(1.0)   # 等发现匹配（main 同款 1s）
        send_ok = True
        rp = None
        for i in range(5):
            m = YomkDdsStd.MString()
            m.data("setname-" + str(i))
            rp = _facade.api_request(
                PUBLISH, PublishRequest(node_name="setname_pub",
                                        topic_name=SN_TOPIC, data=m))
            if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                send_ok = False
            _t1.sleep(0.1)
        check("S1 publish 5 条 → 全部 Succeeded", send_ok, str(rp))
        _t1.sleep(1.0)   # 等投递（main 同款 1s）
        check("S1 对称改名端到端收流 (0,5]（set_name 改名即通）",
              0 < len(got_s1) <= 5, f"received={len(got_s1)}")
        # topic 类型名直读回新名（main 经 debug 节点 topicInfo 读回，本实现
        # get_type_name() 直读回等价替换——发现名即新名）
        tname = handler._nodes["setname_pub"]._topics[SN_TOPIC].get_type_name()
        check("S1 topic 类型名直读回 == std_msgs::msg::dds_::String_"
              "（发现名即新名）",
              tname == K_ROS_TYPE_NAME, repr(tname))

        rp = _facade.api_request(DELETE_NODE, String(value="setname_pub"))
        check("S1 删除 setname_pub Succeeded/ok（退出前清理不变式）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(DELETE_NODE, String(value="setname_sub"))
        check("S1 删除 setname_sub Succeeded/ok（退出前清理不变式）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- S2：不对称改名矩阵（对齐 main S2 实测固化；pub 新名/sub 原名）----
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="mismatch_pub",
                                           domain_id=205))
        check("S2 创建 mismatch_pub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(
            CREATE_NODE, CreateNodeRequest(node_name="mismatch_sub",
                                           domain_id=205))
        check("S2 创建 mismatch_sub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        pub_type2 = YomkDdsStd.MStringPubSubType()
        pub_type2.set_name(K_ROS_TYPE_NAME)   # 仅 pub 端改名
        rp = _facade.api_request(
            CREATE_PUB_TOPIC, CreatePubTopicRequest(
                node_name="mismatch_pub", topic_name=SN_TOPIC_MISMATCH,
                type=pub_type2))
        check("S2 pub 端 set_name(新名) + create_pub_topic Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        got_s2 = []
        sub_type2 = YomkDdsStd.MStringPubSubType()   # sub 端保持原名
        rp = _facade.api_request(
            CREATE_SUB_TOPIC, CreateSubTopicRequest(
                node_name="mismatch_sub", topic_name=SN_TOPIC_MISMATCH,
                type=sub_type2, callback=lambda m: got_s2.append(m.data())))
        check("S2 sub 端保持原名 + create_sub_topic Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        check("S2 sub 端类型名保持 yomk::dds_idl::std_msgs::MString",
              sub_type2.get_name() == "yomk::dds_idl::std_msgs::MString",
              repr(sub_type2.get_name()))

        _t1.sleep(1.0)
        send_ok2 = True
        rp = None
        for i in range(5):
            m = YomkDdsStd.MString()
            m.data("mismatch-" + str(i))
            rp = _facade.api_request(
                PUBLISH, PublishRequest(node_name="mismatch_pub",
                                        topic_name=SN_TOPIC_MISMATCH, data=m))
            if not (rp.status == ResStatus.Succeeded and rp.msg == "ok"):
                send_ok2 = False
            _t1.sleep(0.1)
        check("S2 publish 5 条 → 全部 Succeeded", send_ok2, str(rp))
        _t1.sleep(2.0)   # 观察窗（main 同款 2s）
        # 实测固化（main 原计划预判收 0 被推翻）：两端 Fast DDS 3.x 均携带
        # TypeInformation，EDP 走 tid/TypeObject 兼容性匹配而 tid 与名字无关
        # → set_name 改名在 Fast DDS 内部对跑不隔离；与 ROS2 互通仍走名字匹配
        # （ROS2 端不参与 XTypes 类型发现，退化为 type_name 字符串比较）
        check("S2 不对称改名同主题收 >0（EDP 按 tid/TypeObject 兼容匹配，"
              "名字无关实测固化）",
              len(got_s2) > 0, f"received={len(got_s2)}")

        rp = _facade.api_request(DELETE_NODE, String(value="mismatch_pub"))
        check("S2 删除 mismatch_pub Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = _facade.api_request(DELETE_NODE, String(value="mismatch_sub"))
        check("S2 删除 mismatch_sub Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        # ---- S3：基线探针（对齐 main S3 设施自检语义：无改名对跑窗口收流
        # ≥1，验证 S1/S2 结论非域配置假象；main 的 Log Info + SetCategory
        # Filter + dup2 fd 级捕获属 C++ 设施，Python 无对等设施，日志捕获
        # 差异告知）----
        rp = dds().node("probe_pub").domain(205).create()
        check("S3 建点 probe_pub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("probe_sub").domain(205).create()
        check("S3 建点 probe_sub(domain 205) Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        got_s3 = []
        rp = dds().node("probe_sub").topic(SN_TOPIC).type(
            YomkDdsStd.MStringPubSubType()).sub_cb(
            lambda m: got_s3.append(m.data())).create_sub()
        check("S3 sub 无改名注册 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("probe_pub").topic(SN_TOPIC).type(
            YomkDdsStd.MStringPubSubType()).create_pub()
        check("S3 pub 无改名注册 Succeeded/ok（SN_TOPIC 已释放，重注册复用）",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        _t1.sleep(1.0)
        rp = None
        for i in range(3):
            m = YomkDdsStd.MString()
            m.data("probe-" + str(i))
            rp = dds().node("probe_pub").topic(SN_TOPIC).data(m).publish()
            _t1.sleep(0.1)
        _deadline = _t1.time() + 5.0
        while not got_s3 and _t1.time() < _deadline:
            _t1.sleep(0.1)
        check("S3 基线探针对跑窗口收流 ≥1（设施自检）",
              len(got_s3) >= 1, f"received={len(got_s3)}")
        rp = dds().node("probe_pub").remove()
        check("S3 删除 probe_pub Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rp = dds().node("probe_sub").remove()
        check("S3 删除 probe_sub Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))

        if FAILURES:
            print(f"\n共 {len(FAILURES)} 个用例失败: {FAILURES}")
            return 1
        print("\nset_name 类型名匹配矩阵测试全部通过")
        return 0
    finally:
        server().shutdown()


if __name__ == "__main__":
    sys.exit(main())
