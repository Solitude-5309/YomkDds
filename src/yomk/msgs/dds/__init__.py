# YomkDds 扩展消息子包（并入框架 yomk.msgs 命名空间段，与框架 msgs/<域>/ 同构）。
# 本文件：create_node/load_cfg 请求载荷与环境缺省 helper。
# 载荷命名总则：请求 = 端点驼峰 + Request（Debug/Bag 前缀）、响应 =
# Info/Result；msg 守卫经 unpack(msg, <Type>) 判假（框架按 TYPE_NAME 路由）。
# 纪律：
#   - 零 fastdds 依赖（本文件位于 yomk.dds 导入链上，绑定不得在此引入）；
#   - 环境缺省全部静默：未设置/非法一律回落，不打印不告警。
# 端点登记进度（9 端点清单，每步一个接口）：
#   [x] get_version —— 无载荷端点（忽略载荷，不设专用结构体）
#   [x] create_node —— CreateNodeRequest（本文件）
#   [x] load_cfg —— LoadCfgRequest（本文件）
#   [x] delete_node —— 框架 String 包（节点名在 value 字段，本文件不设结构体）
#   [x] create_pub_topic —— CreatePubTopicRequest + DDSQosProfile（本文件）
#   [x] create_sub_topic —— CreateSubTopicRequest（本文件）
#   [x] publish —— PublishRequest（本文件）
#   [x] loan —— LoanRequest（请求）+ LoanSample（成功响应负载）
#   [x] return_loan —— ReturnLoanRequest（本文件）
import enum
import os

from yomk.msgs import YomkMsg

__all__ = [
    "default_domain_id",
    "use_discover_server",
    "default_udp_discover_servers",
    "default_tcp_discover_servers",
    "use_xml_profile",
    "default_xml_profile_path",
    "DDSHistoryKind",
    "DDSReliability",
    "DDSDurability",
    "DDSLiveliness",
    "DDSQosProfile",
    "CreateNodeRequest",
    "LoadCfgRequest",
    "CreatePubTopicRequest",
    "CreateSubTopicRequest",
    "PublishRequest",
    "LoanRequest",
    "LoanSample",
    "ReturnLoanRequest",
]

# 域号环境值合法上限
DOMAIN_ID_ENV_MAX = 232


def default_domain_id():
    """缺省 DDS 域号（YOMKDDS_DDS_DOMAIN_ID），十进制解析。

    未设置/空串/无数字/尾随非数字/越界(>232)/负值回落 0；前导空白与正号可接受
    （"+5"、" 5" 生效）。静默回落，不打印日志。
    """
    v = os.environ.get("YOMKDDS_DDS_DOMAIN_ID")
    if not v:
        return 0
    i, n = 0, len(v)
    while i < n and v[i] in " \t\n\v\f\r":  # 前导空白
        i += 1
    if i < n and v[i] == "+":
        i += 1
    elif i < n and v[i] == "-":
        return 0  # 负值一律回落 0
    j = i
    while j < n and "0" <= v[j] <= "9":
        j += 1
    if j == i or j != n:  # 无数字或尾随非数字
        return 0
    value = int(v[i:j])
    if value > DOMAIN_ID_ENV_MAX:
        return 0
    return value


def use_discover_server():
    """发现服务器直配总开关（YOMKDDS_USE_DISCOVER_SERVER）。

    仅当整串 lower 后为 "true" 或 "1" 时为真（"True"/"TRUE" 均开）；
    未设置与其余取值一律 False，静默不打印。
    """
    v = os.environ.get("YOMKDDS_USE_DISCOVER_SERVER")
    if v is None:
        return False
    s = v.lower()
    return s == "true" or s == "1"


def default_udp_discover_servers():
    """缺省 UDP 通道发现服务器聚合串（YOMKDDS_UDP_DISCOVER_SERVERS）。

    总开关关闭时空串（env 已设置也忽略）；开启时取 env 原值（未设置 → 空串）。
    空串=不直配；聚合串合法性由建点时校验，非法串显式报错而非静默退化成多播发现。
    """
    if not use_discover_server():
        return ""
    return os.environ.get("YOMKDDS_UDP_DISCOVER_SERVERS") or ""


def default_tcp_discover_servers():
    """缺省 TCP 通道发现服务器聚合串（YOMKDDS_TCP_DISCOVER_SERVERS）。

    语义同 default_udp_discover_servers，通道为 TCP。
    """
    if not use_discover_server():
        return ""
    return os.environ.get("YOMKDDS_TCP_DISCOVER_SERVERS") or ""


def use_xml_profile():
    """XML profiles 自动加载总开关（YOMKDDS_USE_XML_PROFILE）。

    仅当整串 lower 后为 "true" 或 "1" 时为真（"True"/"TRUE" 均开）；
    未设置与其余取值一律 False，静默不打印。
    """
    v = os.environ.get("YOMKDDS_USE_XML_PROFILE")
    if v is None:
        return False
    s = v.lower()
    return s == "true" or s == "1"


def default_xml_profile_path():
    """缺省 XML profiles 路径（YOMKDDS_XML_PROFILE_PATH）。

    总开关关闭时空串（env 已设置也忽略）；开启时取 env 原值（未设置 → 空串）。
    路径合法性由 load_cfg 端点校验；空串由调用方静默跳过加载。
    """
    if not use_xml_profile():
        return ""
    return os.environ.get("YOMKDDS_XML_PROFILE_PATH") or ""


class CreateNodeRequest(YomkMsg):
    """create_node 请求载荷。

    None 项构造期读环境变量缺省（逐次构造求值）；显式传参直用不读 env。
    node_name 无环境缺省，空名由端点校验报错。直配聚合串格式 "ip[:port]"，
    多 server 分号分隔，非法串在建点时失败并回显原因。TYPE_NAME 由框架自动
    生成（yomk.msgs.CreateNodeRequest），禁手写。
    """

    def __init__(self, node_name="", domain_id=None,
                 udp_discover_server_locator=None, tcp_discover_server_locator=None):
        super().__init__()
        self.node_name = node_name  # 唯一节点名，非空（端点层校验）
        self.domain_id = default_domain_id(
        ) if domain_id is None else domain_id  # [0,232]
        self.udp_discover_server_locator = (
            default_udp_discover_servers() if udp_discover_server_locator is None
            else udp_discover_server_locator)  # UDP 通道直配聚合串
        self.tcp_discover_server_locator = (
            default_tcp_discover_servers() if tcp_discover_server_locator is None
            else tcp_discover_server_locator)  # TCP 通道直配聚合串


class LoadCfgRequest(YomkMsg):
    """load_cfg 请求载荷。

    xml_path None 构造期读环境变量缺省（总开关门控，逐次构造求值）；
    显式传参直用不读 env。成功仅证明文件可解析并缓存 raw 串；
    profiles 在后续 create_node 建点时按三级提取链叠加。
    TYPE_NAME 由框架自动生成（yomk.msgs.LoadCfgRequest），禁手写。
    """

    def __init__(self, xml_path=None):
        super().__init__()
        self.xml_path = (
            default_xml_profile_path() if xml_path is None else xml_path)


class DDSHistoryKind(enum.IntEnum):
    # 历史策略：Unset = 哨兵（不覆盖底座）
    Unset = 0
    KEEP_LAST = 1
    KEEP_ALL = 2


class DDSReliability(enum.IntEnum):
    # 可靠性：Unset = 哨兵（不覆盖底座）
    Unset = 0
    RELIABLE = 1
    BEST_EFFORT = 2


class DDSDurability(enum.IntEnum):
    # 持久性：Unset = 哨兵（不覆盖底座）
    Unset = 0
    TRANSIENT_LOCAL = 1
    VOLATILE = 2


class DDSLiveliness(enum.IntEnum):
    # 存活确认：Unset = 哨兵（不覆盖底座）
    Unset = 0
    AUTOMATIC = 1
    MANUAL_BY_TOPIC = 2


class DDSQosProfile:
    # 端点 QoS 描述（8 项哨兵缺省：Unset / < 0 = 不覆盖，保持 Fast DDS 底座；
    # 非哨兵项逐项覆盖）。翻译在节点层 _to_writer_qos（枚举到 policy 显式
    # 映射，与绑定内部枚举解耦，不做数值直译）。
    def __init__(self, history_kind=DDSHistoryKind.Unset, depth=-1,
                 reliability=DDSReliability.Unset, durability=DDSDurability.Unset,
                 liveliness=DDSLiveliness.Unset, deadline_ns=-1,
                 lifespan_ns=-1, liveliness_lease_ns=-1):
        self.history_kind = history_kind
        # KEEP_LAST 历史深度；KEEP_ALL 时忽略
        self.depth = depth
        self.reliability = reliability
        self.durability = durability
        self.liveliness = liveliness
        # deadline period（纳秒）
        self.deadline_ns = deadline_ns
        # 消息寿命（纳秒，writer 侧策略；订阅端翻译时忽略）
        self.lifespan_ns = lifespan_ns
        # liveliness lease（纳秒；须大于底座 announcement period 才合法）
        self.liveliness_lease_ns = liveliness_lease_ns

    @classmethod
    def ros2_default_publisher(cls):
        # ROS2 发布端底座：KEEP_LAST(10)+RELIABLE+VOLATILE+AUTOMATIC
        # （offered 匹配任意 ROS2 请求）；时间三项保持 -1（底座 ∞ 等值 ROS2 默认）
        return cls(history_kind=DDSHistoryKind.KEEP_LAST, depth=10,
                   reliability=DDSReliability.RELIABLE,
                   durability=DDSDurability.VOLATILE,
                   liveliness=DDSLiveliness.AUTOMATIC)

    @classmethod
    def ros2_default_subscriber(cls):
        # ROS2 订阅端底座：KEEP_LAST(10)+BEST_EFFORT+VOLATILE+AUTOMATIC
        # （requested 匹配任意 offer；注意 RELIABLE 版订阅 BEST_EFFORT
        # 话题收不到）
        return cls(history_kind=DDSHistoryKind.KEEP_LAST, depth=10,
                   reliability=DDSReliability.BEST_EFFORT,
                   durability=DDSDurability.VOLATILE,
                   liveliness=DDSLiveliness.AUTOMATIC)

    @classmethod
    def ros2_sensor_data(cls):
        # ROS2 sensor-data 底座（两端通用）：KEEP_LAST(5)+BEST_EFFORT+
        # VOLATILE+AUTOMATIC
        return cls(history_kind=DDSHistoryKind.KEEP_LAST, depth=5,
                   reliability=DDSReliability.BEST_EFFORT,
                   durability=DDSDurability.VOLATILE,
                   liveliness=DDSLiveliness.AUTOMATIC)


class CreatePubTopicRequest(YomkMsg):
    """create_pub_topic 请求载荷。

    type 为消息类型实例（XxxPubSubType()，caller 构造；服务端持有引用，
    Python 引用语义无所有权转移负担）；qos None 构造期回落全哨兵
    DDSQosProfile（保持 Fast DDS 底座）。
    TYPE_NAME 由框架自动生成（yomk.msgs.CreatePubTopicRequest），禁手写。
    """

    def __init__(self, node_name=None, topic_name=None, type=None, qos=None):
        super().__init__()
        self.node_name = node_name
        self.topic_name = topic_name
        self.type = type
        self.qos = qos if qos is not None else DDSQosProfile()


class CreateSubTopicRequest(YomkMsg):
    """create_sub_topic 请求载荷。

    type 为消息类型实例（XxxPubSubType()，caller 构造；服务端持有引用）；
    callback 为逐条消息回调（callable，收到一条调用一次；消息实例仅回调
    期间有效——复用接收缓冲，下一条到达即覆盖）；qos None 构造期回落全
    哨兵 DDSQosProfile。TYPE_NAME 由框架自动生成
    （yomk.msgs.CreateSubTopicRequest），禁手写。
    """

    def __init__(self, node_name=None, topic_name=None, type=None,
                 callback=None, qos=None):
        super().__init__()
        self.node_name = node_name
        self.topic_name = topic_name
        self.type = type
        self.callback = callback
        self.qos = qos if qos is not None else DDSQosProfile()


class PublishRequest(YomkMsg):
    """publish 请求载荷。

    data 为消息实例（借用语义：publish 同步写入，caller 保留并自行管理
    其生命周期——Python 引用语义天然借用）。TYPE_NAME 由框架自动生成
    （yomk.msgs.PublishRequest），禁手写。
    """

    def __init__(self, node_name=None, topic_name=None, data=None):
        super().__init__()
        self.node_name = node_name
        self.topic_name = topic_name
        self.data = data


class LoanRequest(YomkMsg):
    """loan 请求载荷。

    TYPE_NAME 由框架自动生成（yomk.msgs.LoanRequest），禁手写。
    """

    def __init__(self, node_name=None, topic_name=None):
        super().__init__()
        self.node_name = node_name
        self.topic_name = topic_name


class LoanSample(YomkMsg):
    """loan 成功响应负载。

    sample 为借出样本（writer 池内待发缓冲；填值后经链式 data()...publish()
    发布，每次 write 后指针即被中间件收回，须重新借出）。绑定 Fast-DDS-python
    2.6.1 未暴露可用借出通道（DataWriter.loan_sample 的 void*& 出参在 Python
    侧无可写引用类型，实测不可调用；discard_loan 未暴露），当前恒为 None。
    TYPE_NAME 由框架自动生成（yomk.msgs.LoanSample），禁手写。
    """

    def __init__(self, sample=None):
        super().__init__()
        self.sample = sample


class ReturnLoanRequest(YomkMsg):
    """return_loan 请求载荷。

    sample 为待归还的借出样本（/loan 借出的 writer 池缓冲；归还成功后指针
    即失效，不得再访问——已发布的样本不经此归还，发布即交回中间件）。
    TYPE_NAME 由框架自动生成（yomk.msgs.ReturnLoanRequest），禁手写。
    """

    def __init__(self, node_name=None, topic_name=None, sample=None):
        super().__init__()
        self.node_name = node_name
        self.topic_name = topic_name
        self.sample = sample
