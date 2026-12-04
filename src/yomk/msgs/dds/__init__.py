# YomkDds 扩展消息子包（并入框架 yomk.msgs 命名空间段，与框架 msgs/<域>/ 同构）。
# 本文件：create_node 请求载荷与环境缺省 helper（参照 C++ main include/dds/
# YomkDdsPayload.h 的 CreateNodeRequest 与 YomkDdsDefault* config helpers——同一
# 产品的两个语言版本，功能相同、实现互相独立，参照其既有设计加速落地）。
# 载荷命名参照 C++ 套件总则：请求 = 端点驼峰 + Request（Debug/Bag 前缀）、响应 =
# Info/Result；msg 守卫经 unpack(msg, <Type>) 判假（框架按 TYPE_NAME 路由，契约 §3.8）。
# 纪律：
#   - 零 fastdds 依赖（本文件位于 yomk.dds 导入链上，绑定不得在此引入）；
#   - 环境缺省全部静默：未设置/非法一律回落，不打印不告警（契约 §4）。
# 端点登记进度（参照 C++ main 的 9 端点清单，每步一个接口）：
#   [x] get_version —— 无载荷端点（忽略载荷，不设专用结构体）
#   [x] create_node —— CreateNodeRequest（本文件）
#   [ ] load_cfg / delete_node / create_pub_topic / create_sub_topic
#       / publish / loan / return_loan —— 载荷结构随各接口计划段逐步登记
import os

from yomk.msgs import YomkMsg

__all__ = [
    "default_domain_id",
    "use_discover_server",
    "default_udp_discover_servers",
    "default_tcp_discover_servers",
    "CreateNodeRequest",
]

# 域号环境值合法上限（对位 C++ kDomainIdEnvMax）
DOMAIN_ID_ENV_MAX = 232


def default_domain_id():
    """缺省 DDS 域号（YOMKDDS_DDS_DOMAIN_ID），逐字模拟 C++ strtoul(v, &end, 10)。

    未设置/空串/无数字/尾随非数字/越界(>232)/负值回落 0；前导空白与正负号按
    strtoul 语义接受（"+5"、" 5" 生效，"-1" 经 unsigned long 回绕为巨大无符号数，
    必 >232 故回落 0）。静默回落，不打印日志（契约 §4）。
    """
    v = os.environ.get("YOMKDDS_DDS_DOMAIN_ID")
    if not v:
        return 0
    i, n = 0, len(v)
    while i < n and v[i] in " \t\n\v\f\r":  # isspace 前导空白
        i += 1
    if i < n and v[i] == "+":
        i += 1
    elif i < n and v[i] == "-":
        return 0  # 负号经 strtoul 回绕必 > 232，等价直接回落
    j = i
    while j < n and "0" <= v[j] <= "9":
        j += 1
    if j == i or j != n:  # 无数字（end==v）或尾随非数字（*end != '\0'）
        return 0
    value = int(v[i:j])
    if value > DOMAIN_ID_ENV_MAX:
        return 0
    return value


def use_discover_server():
    """发现服务器直配总开关（YOMKDDS_USE_DISCOVER_SERVER）。

    仅当整串 lower 后为 "true" 或 "1" 时为真（C++ 逐字符 tolower 后整串比较，
    "True"/"TRUE" 均开）；未设置与其余取值一律 False，静默不打印（契约 §4）。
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


class CreateNodeRequest(YomkMsg):
    """create_node 请求载荷（参照 C++ payload::dds::CreateNodeRequest）。

    None 项构造期读环境变量缺省（对齐 C++ 类内缺省初始化器逐次构造求值）；
    显式传参直用不读 env。node_name 无环境缺省（C++ 默认空串，空名由端点校验
    报错）。直配聚合串格式 "ip[:port]"，多 server 分号分隔，非法串在建点时失败
    并回显原因。TYPE_NAME 由框架自动生成（yomk.msgs.CreateNodeRequest），禁手写。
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
