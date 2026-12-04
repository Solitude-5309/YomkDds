# FastDDS 节点层（对齐 C++ main 分支 src/FastDDSNode.h/.cpp 的 setDomainId 与析构，等价移植）。
# FastDDSNode 由 YomkDdsHandler 持有（每个 node_name 一个实例）；本阶段范围仅 create_node
# 所需的建点与清理——topic/pub/sub/publish/loan 随后续端点逐步补齐（C++ 对位方法
# createPubTopic/createSubTopic/publish/loan/returnLoan 届时接入）。
# 纪律：
#   1. import fastdds 延迟到函数内——保持 yomk.dds 导入链不加载绑定（get_version 等
#      纯查询路径零开销，契约测试不触碰绑定）；
#   2. 本类方法均由 handler 级 threading.Lock 串行化调用（对齐 C++ 建点必须在 mtx_ 内
#      的实测纪律：factory 单例 lazy-init 非线程安全）——现阶段不引入节点级锁，
#      topic/pub/sub 端点引入节点内并发路径时再加；
#   3. 建点失败不内部回滚已建资源（对齐 C++：C++ 由 unique_ptr 析构清理，Python 无
#      析构保证，由调用方显式 teardown()——handler 建点失败分支与 delete_node 复用）。
#
# 绑定签名差异（Fast-DDS-python 2.6.1，以官方 hello_world 示例为准）：
#   C++ create_participant(domainId, qos, listener, mask) / create_publisher(qos, listener, mask)
#   在绑定侧为 create_participant(domainId, qos) / create_publisher(qos) / create_subscriber(qos)
#   （不带 listener/mask 形参）——C++ StatusMask::none() 的"无 listener、不收状态回调"语义
#   在绑定不传 listener 时等价，建点行为一致。
#
# 差异告知（XML 提取链）：C++ setDomainId 经 participantQosFromXml 走三级提取链（按节点名
# profile → 默认档 → 全落空重置 DEFAULT 底座），随 load_cfg 端点接线；本阶段 spec.xml
# 恒为空串（load_cfg 未实现），提取链跳过路径与 C++ 逐字一致。

from .FastDDSXmlHelper import ParticipantQosSpec, apply_discovery_servers


class FastDDSNode:
    # 单节点 DDS 参与者容器（对位 C++ FastDDSNode；仅可成功一次惰性创建。节点名经
    # SPDP 发现传播，创建时固化不可改，超长自动截断）
    def __init__(self):
        self.participant_ = None
        self.publisher_ = None    # 发布者，拥有全部 writer（后续端点）
        self.subscriber_ = None   # 订阅者，拥有全部 reader（后续端点）

    def set_domain_id(self, domain_id, node_name="", spec=None) -> str:
        """建参与者（仅可成功一次）：合成 QoS 并创建 participant/publisher/subscriber。

        返回 "" = 成功；非空 = 失败原因（直配逐字原因 / "setDomainId error" /
        "node already initialized"）。失败不内部回滚已建资源，由调用方 teardown()（纪律 3）。
        spec 为 ParticipantQosSpec（FastDDSXmlHelper），None 视为空 spec。
        """
        if self.participant_ is not None:
            # C++ "仅可成功一次"守卫；handler 查重先行，此为第二道防御
            return "node already initialized"
        if spec is None:
            spec = ParticipantQosSpec()

        import fastdds  # 延迟加载：见文件头纪律 1

        # 节点名经 SPDP 发现传播，创建时固化不可改；XML 提取整体填充 qos（含 name）时，
        # 节点名必须在提取后最终覆盖，不可被 XML 顶掉（对齐 C++ setDomainId 注释）
        qos = fastdds.DomainParticipantQos()  # 对位 PARTICIPANT_QOS_DEFAULT
        if spec.xml:
            # XML 三级提取链（C++ participantQosFromXml：按节点名 profile → 默认档 →
            # 全落空重置 DEFAULT）随 load_cfg 端点接线；load_cfg 未实现前 spec.xml 恒为空，
            # 本分支不触达
            pass
        if spec.udp_server_spec or spec.tcp_server_spec:
            # 发现服务器直配覆盖 XML discoveryServersList 打底（直配 > XML > 默认）；
            # 任一 spec 非法整体失败，不触碰 qos、不建点（对齐 C++）
            err = apply_discovery_servers(
                qos, spec.udp_server_spec, spec.tcp_server_spec)
            if err:
                return err
        if node_name:
            qos.name(node_name)

        factory = fastdds.DomainParticipantFactory.get_instance()
        self.participant_ = factory.create_participant(domain_id, qos)
        if self.participant_ is None:
            return "setDomainId error"

        # 缺省 QoS 底座（对位 C++ PUBLISHER/SUBSCRIBER_QOS_DEFAULT）；签名差异见文件头
        self.publisher_ = self.participant_.create_publisher(
            fastdds.PublisherQos())
        self.subscriber_ = self.participant_.create_subscriber(
            fastdds.SubscriberQos())
        if self.publisher_ is None or self.subscriber_ is None:
            # 对齐 C++：不回滚 participant，资源由调用方 teardown() 清理
            return "setDomainId error"
        return ""

    def teardown(self) -> None:
        """清理节点全部 DDS 资源（对位 C++ 析构：contained → participant）；幂等。

        现阶段 delete_contained_entities 覆盖 publisher/subscriber；后续端点引入的
        reader/writer/topic 仍由其统一清理——C++ 手工逐级删是为按 SubInfo/PubInfo 释放
        data 缓冲与 listener，Python 对应管理随相应端点补齐。
        """
        if self.participant_ is None:
            return
        import fastdds  # 延迟加载：见文件头纪律 1

        self.participant_.delete_contained_entities()
        fastdds.DomainParticipantFactory.get_instance().delete_participant(self.participant_)
        self.participant_ = None
        self.publisher_ = None
        self.subscriber_ = None
