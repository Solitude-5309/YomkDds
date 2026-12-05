# FastDDS 节点层。
# FastDDSNode 由 YomkDdsHandler 持有（每个 node_name 一个实例）；范围：建点与
# 清理 + 发布/订阅主题注册（create_pub_topic / create_sub_topic）+ 消息发布
# （publish）+ 借出发布缓冲（loan，绑定缺借出通道恒失败）+ 归还未发布的借出
# 缓冲（return_loan，绑定缺归还通道恒失败）。
# 纪律：
#   1. import fastdds 延迟到函数内——保持 yomk.dds 导入链不加载绑定（get_version 等
#      纯查询路径零开销，服务层测试不触碰绑定）；
#   2. 本类方法均由 handler 级 threading.Lock 串行化调用（factory 单例惰性初始化
#      非线程安全）——现阶段不引入节点级锁，topic/pub/sub 端点引入节点内并发路径
#      时再加；
#   3. 建点失败不内部回滚已建资源——Python 无确定性析构保证，由调用方显式
#      teardown()（handler 建点失败分支与 delete_node 复用）。
#
# 绑定建点签名（Fast-DDS-python 2.6.1，以官方 hello_world 示例为准）：
#   create_participant(domainId, qos) / create_publisher(qos) / create_subscriber(qos)
#   不传 listener 即不收内置端点状态回调，建点行为不受影响。
#
# 差异告知（TCP 直配）：绑定（Fast-DDS-python 2.6.1）未导出 TCPv4 传输描述符，
# 直配 TCP 项照推 TCPv4 locator、建点成功但实际连通待绑定升级（详见
# FastDDSXmlHelper 文件头差异告知与 XML profiles 传输方案）。

from .FastDDSXmlHelper import (ParticipantQosSpec, apply_discovery_servers,
                               participant_qos_from_xml)
from yomk.msgs.dds import (DDSDurability, DDSHistoryKind, DDSLiveliness,
                           DDSReliability)

_NS_PER_SEC = 1000000000
_PUBSUB_TYPE_SUFFIX = "PubSubType"


def _data_class_of(type):
    # 从消息类型实例反查数据类：生成的 XxxPubSubType 与数据类 Xxx 同模块、
    # 类名固定后缀约定（fastddsgen 保证）。绑定 create_data() 返回 SwigPyObject
    # 无字段访问价值，订阅接收缓冲须用数据类实例。
    import importlib
    cls = type.__class__
    return getattr(importlib.import_module(cls.__module__),
                   cls.__name__[:-len(_PUBSUB_TYPE_SUFFIX)])


def _to_duration(ns):
    # 纳秒 → Duration_t（秒 + 剩余纳秒），与绑定 Duration_t(sec, nsec) 序一致
    import fastdds  # 延迟加载：见文件头纪律 1
    return fastdds.Duration_t(int(ns // _NS_PER_SEC), int(ns % _NS_PER_SEC))


def _to_writer_qos(p, qos):
    # DDSQosProfile → DataWriterQos：起点为调用方已拷贝的 DataWriterQos() 底座，
    # 非哨兵项（非 Unset / >= 0）逐项覆盖；枚举到 policy 显式映射（公共枚举与
    # 绑定内部枚举解耦，不做数值直译）。由 handler 级锁串行调用（纪律 2）。
    import fastdds  # 延迟加载：见文件头纪律 1
    if p.history_kind != DDSHistoryKind.Unset:
        qos.history().kind = (
            fastdds.KEEP_LAST_HISTORY_QOS
            if p.history_kind == DDSHistoryKind.KEEP_LAST
            else fastdds.KEEP_ALL_HISTORY_QOS)
    # 未设 historyKind 时底座即 KEEP_LAST，depth 覆盖同样生效
    if p.depth >= 0 and p.history_kind != DDSHistoryKind.KEEP_ALL:
        qos.history().depth = p.depth
    if p.reliability != DDSReliability.Unset:
        qos.reliability().kind = (
            fastdds.RELIABLE_RELIABILITY_QOS
            if p.reliability == DDSReliability.RELIABLE
            else fastdds.BEST_EFFORT_RELIABILITY_QOS)
    if p.durability != DDSDurability.Unset:
        qos.durability().kind = (
            fastdds.TRANSIENT_LOCAL_DURABILITY_QOS
            if p.durability == DDSDurability.TRANSIENT_LOCAL
            else fastdds.VOLATILE_DURABILITY_QOS)
    if p.liveliness != DDSLiveliness.Unset:
        qos.liveliness().kind = (
            fastdds.AUTOMATIC_LIVELINESS_QOS
            if p.liveliness == DDSLiveliness.AUTOMATIC
            else fastdds.MANUAL_BY_TOPIC_LIVELINESS_QOS)
    if p.deadline_ns >= 0:
        qos.deadline().period = _to_duration(p.deadline_ns)
    if p.lifespan_ns >= 0:
        qos.lifespan().duration = _to_duration(p.lifespan_ns)
    if p.liveliness_lease_ns >= 0:
        qos.liveliness().lease_duration = _to_duration(p.liveliness_lease_ns)


def _to_reader_qos(p, qos):
    # reader 版：无 lifespan（writer 侧策略，翻译时忽略），其余同构 _to_writer_qos。
    # 由 handler 级锁串行调用（纪律 2）。
    import fastdds  # 延迟加载：见文件头纪律 1
    if p.history_kind != DDSHistoryKind.Unset:
        qos.history().kind = (
            fastdds.KEEP_LAST_HISTORY_QOS
            if p.history_kind == DDSHistoryKind.KEEP_LAST
            else fastdds.KEEP_ALL_HISTORY_QOS)
    # 未设 historyKind 时底座即 KEEP_LAST，depth 覆盖同样生效
    if p.depth >= 0 and p.history_kind != DDSHistoryKind.KEEP_ALL:
        qos.history().depth = p.depth
    if p.reliability != DDSReliability.Unset:
        qos.reliability().kind = (
            fastdds.RELIABLE_RELIABILITY_QOS
            if p.reliability == DDSReliability.RELIABLE
            else fastdds.BEST_EFFORT_RELIABILITY_QOS)
    if p.durability != DDSDurability.Unset:
        qos.durability().kind = (
            fastdds.TRANSIENT_LOCAL_DURABILITY_QOS
            if p.durability == DDSDurability.TRANSIENT_LOCAL
            else fastdds.VOLATILE_DURABILITY_QOS)
    if p.liveliness != DDSLiveliness.Unset:
        qos.liveliness().kind = (
            fastdds.AUTOMATIC_LIVELINESS_QOS
            if p.liveliness == DDSLiveliness.AUTOMATIC
            else fastdds.MANUAL_BY_TOPIC_LIVELINESS_QOS)
    if p.deadline_ns >= 0:
        qos.deadline().period = _to_duration(p.deadline_ns)
    if p.liveliness_lease_ns >= 0:
        qos.liveliness().lease_duration = _to_duration(p.liveliness_lease_ns)


class FastDDSNode:
    # 单节点 DDS 参与者容器（仅可成功一次惰性创建。节点名经
    # SPDP 发现传播，创建时固化不可改，超长自动截断）
    def __init__(self):
        self.participant_ = None
        self.publisher_ = None    # 发布者，拥有全部 writer
        self.subscriber_ = None   # 订阅者，拥有全部 reader（后续端点）
        # topic 共享表：name -> Topic（pub/sub 两侧复用；同名同类型复用，
        # 同名异类型拒绝）
        self._topics = {}
        # 发布主题登记表：name -> {"type": TypeSupport, "writer": DataWriter}
        self._pub_topics = {}
        # 订阅主题登记表：name -> {"type": TypeSupport, "reader": DataReader,
        # "data": 数据类实例接收缓冲, "listener": 绑定 Listener 实例}
        self._sub_topics = {}

    def set_domain_id(self, domain_id, node_name="", spec=None) -> str:
        """建参与者（仅可成功一次）：合成 QoS 并创建 participant/publisher/subscriber。

        返回 "" = 成功；非空 = 失败原因（直配逐字原因 / "setDomainId error" /
        "node already initialized"）。失败不内部回滚已建资源，由调用方 teardown()（纪律 3）。
        spec 为 ParticipantQosSpec（FastDDSXmlHelper），None 视为空 spec。
        """
        if self.participant_ is not None:
            # 仅可成功一次守卫；handler 查重先行，此为第二道防御
            return "node already initialized"
        if spec is None:
            spec = ParticipantQosSpec()

        import fastdds  # 延迟加载：见文件头纪律 1

        # 节点名经 SPDP 发现传播，创建时固化不可改；XML 提取整体填充 qos（含 name）时，
        # 节点名必须在提取后最终覆盖，不可被 XML 顶掉
        qos = fastdds.DomainParticipantQos()  # 缺省 participant QoS 底座
        if spec.xml:
            # XML 三级提取链打底（按节点名 profile → 默认档 → 全落空重置 DEFAULT）；
            # 提取整体填充 qos 含 name，节点名在下方最终覆盖（不可被 XML 顶掉）
            qos = participant_qos_from_xml(qos, node_name, spec.xml)
        if spec.udp_server_spec or spec.tcp_server_spec:
            # 发现服务器直配覆盖 XML discoveryServersList 打底（直配 > XML > 默认）；
            # 任一 spec 非法整体失败，不触碰 qos、不建点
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

        # 缺省 QoS 底座；绑定建点签名见文件头
        self.publisher_ = self.participant_.create_publisher(
            fastdds.PublisherQos())
        self.subscriber_ = self.participant_.create_subscriber(
            fastdds.SubscriberQos())
        if self.publisher_ is None or self.subscriber_ is None:
            # 不回滚 participant，资源由调用方 teardown() 清理（文件头纪律 3）
            return "setDomainId error"
        return ""

    def create_pub_topic(self, topic_name, type, qos) -> bool:
        """注册发布主题：类型注册 → topic 建/复用 → 哨兵 QoS 翻译 → 建 writer。

        返回 True = 成功（writer 已入登记表）；False = 失败（未建点/未累积
        type/主题重名/同名异类型/create_datawriter 失败，含 QoS 非法组合）。
        type 为消息类型实例（XxxPubSubType()，不重命名类型——对齐公共行为）；
        qos 为 DDSQosProfile（None 视为全哨兵）。datawriter 失败且 topic 为
        本次新建才删 topic（回滚范围与公共行为一致）；由 handler 级锁串行
        调用（文件头纪律 2），节点内不另加锁。
        """
        if (self.participant_ is None or self.publisher_ is None
                or type is None or topic_name in self._pub_topics):
            return False
        if qos is None:
            from yomk.msgs.dds import DDSQosProfile
            qos = DDSQosProfile()

        import fastdds  # 延迟加载：见文件头纪律 1

        ts = fastdds.TypeSupport(type)
        self.participant_.register_type(ts)
        topic_existed = topic_name in self._topics
        topic = self._get_or_create_topic(topic_name, type.get_name())
        if topic is None:
            return False
        wqos = fastdds.DataWriterQos()
        _to_writer_qos(qos, wqos)
        writer = self.publisher_.create_datawriter(topic, wqos)
        if writer is None:
            if not topic_existed:
                self.participant_.delete_topic(topic)
                self._topics.pop(topic_name, None)
            return False
        self._pub_topics[topic_name] = {"type": ts, "writer": writer}
        return True

    def create_sub_topic(self, topic_name, type, callback, qos) -> bool:
        """注册订阅主题：类型注册 → topic 建/复用 → 接收缓冲 → Listener →
        哨兵 QoS 翻译 → 建 reader（回调经绑定内部接收线程逐条投递）。

        返回 True = 成功（reader 已入登记表）；False = 失败（未建点/未累积
        type/主题重名/同名异类型/create_datareader 失败，含 QoS 非法组合）。
        callback 收到一条调用一次，消息实例仅回调期间有效（复用接收缓冲，
        下一条到达即覆盖——对齐公共行为）；由 handler 级锁串行调用（文件头
        纪律 2），节点内不另加锁。
        """
        if (self.participant_ is None or self.subscriber_ is None
                or type is None or callback is None
                or topic_name in self._sub_topics):
            return False
        if qos is None:
            from yomk.msgs.dds import DDSQosProfile
            qos = DDSQosProfile()

        import fastdds  # 延迟加载：见文件头纪律 1

        ts = fastdds.TypeSupport(type)
        self.participant_.register_type(ts)
        topic_existed = topic_name in self._topics
        topic = self._get_or_create_topic(topic_name, type.get_name())
        if topic is None:
            return False

        data = _data_class_of(type)()   # 接收缓冲（复用，对齐公共行为）

        # Listener 类绑定基类须类定义时可得（纪律 1），函数内定义
        class SubListener(fastdds.DataReaderListener):
            def __init__(self, data, cb):
                super().__init__()
                self._data = data
                self._cb = cb

            def on_data_available(self, reader):
                # legacyTake 等价路径：take_next_sample 循环 + valid_data/
                # ALIVE 过滤（loan 零拷贝路径随后续 loan 端点段评估）
                info = fastdds.SampleInfo()
                while fastdds.RETCODE_OK == reader.take_next_sample(
                        self._data, info):
                    if (info.valid_data
                            and info.instance_state
                            == fastdds.ALIVE_INSTANCE_STATE):
                        self._cb(self._data)

        listener = SubListener(data, callback)
        rqos = fastdds.DataReaderQos()
        _to_reader_qos(qos, rqos)
        reader = self.subscriber_.create_datareader(topic, rqos, listener)
        if reader is None:
            if not topic_existed:
                self.participant_.delete_topic(topic)
                self._topics.pop(topic_name, None)
            return False
        self._sub_topics[topic_name] = {"type": ts, "reader": reader,
                                        "data": data, "listener": listener}
        return True

    def publish(self, topic_name, data) -> bool:
        """向已注册发布主题同步发布一条消息。

        返回 True = write 成功；False = 失败（主题未注册/writer 空/数据空，
        含未建点——登记表空自然失败）。data 为消息实例（借用语义：同步
        写入，caller 保留引用，write 返回后 caller 自行管理其生命周期）；
        由 handler 级锁串行调用（文件头纪律 2），节点内不另加锁。
        """
        info = self._pub_topics.get(topic_name)
        if info is None or info["writer"] is None or data is None:
            return False
        import fastdds  # 延迟加载：见文件头纪律 1
        return info["writer"].write(data) == fastdds.RETCODE_OK

    def loan(self, topic_name):
        """借出发布缓冲：返回池内待发样本，None = 失败。

        差异告知：绑定 Fast-DDS-python 2.6.1 未暴露可用借出通道
        （DataWriter.loan_sample 的 void*& 出参在 Python 侧无可写引用
        类型——SwigPyObject/ctypes 实测均 TypeError/ValueError；
        discard_loan 未暴露），借出恒失败返回 None——业务以判空分支
        回退普通发布路径（data()...publish()），与公共行为失败分支
        语义一致。主题未注册/writer 空同样返回 None；由 handler 级锁
        串行调用（文件头纪律 2），节点内不另加锁。
        """
        info = self._pub_topics.get(topic_name)
        if info is None or info["writer"] is None:
            return None
        # 绑定缺借出通道（见 docstring），借出恒失败
        return None

    def return_loan(self, topic_name, sample) -> bool:
        """归还未发布的借出缓冲：返回 True = 归还成功，False = 失败。

        差异告知：绑定 Fast-DDS-python 2.6.1 未暴露 discard_loan（dir 无此
        方法），归还恒失败返回 False——借出恒失败场景下业务本无样本可归还，
        判空分支即可覆盖；已发布的样本不经此归还（发布即交回中间件）。主题
        未注册/writer 空/样本空同样返回 False；由 handler 级锁串行调用
        （文件头纪律 2），节点内不另加锁。
        """
        info = self._pub_topics.get(topic_name)
        if info is None or info["writer"] is None or sample is None:
            return False
        # 绑定缺归还通道（见 docstring），归还恒失败
        return False

    def _get_or_create_topic(self, topic_name, type_name):
        # topic 共享表：同名同类型复用；同名异类型拒绝（None）。
        # 新建失败（含 DDS 层同名异类型拒绝）返回 None
        import fastdds  # 延迟加载：见文件头纪律 1
        topic = self._topics.get(topic_name)
        if topic is not None:
            return topic if topic.get_type_name() == type_name else None
        topic = self.participant_.create_topic(
            topic_name, type_name, fastdds.TopicQos())
        if topic is not None:
            self._topics[topic_name] = topic
        return topic

    def teardown(self) -> None:
        """清理节点全部 DDS 资源（先 contained 后 participant）；幂等。

        现阶段 delete_contained_entities 覆盖 publisher/subscriber 及其辖下
        writer/topic；后续端点引入的 reader 与节点自管资源（接收缓冲等）随
        相应端点引入后纳入其统一清理。登记表（topics/pub_topics）随之清空。
        """
        if self.participant_ is None:
            return
        import fastdds  # 延迟加载：见文件头纪律 1

        self.participant_.delete_contained_entities()
        fastdds.DomainParticipantFactory.get_instance().delete_participant(self.participant_)
        self.participant_ = None
        self.publisher_ = None
        self.subscriber_ = None
        # writer/reader/topic 由 delete_contained_entities 统一销毁；登记表
        # 随之清空（悬挂引用不再指向有效实体；回调随 reader 销毁停止投递）
        self._topics = {}
        self._pub_topics = {}
        self._sub_topics = {}
