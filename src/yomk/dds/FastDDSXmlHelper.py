# FastDDS participant 级直配辅助层（对齐 C++ main 分支 src/FastDDSXmlHelper.h，逐函数等价移植）。
# 职责：发现服务器直配聚合串的解析与应用——
#   parse_server_locator     "ip[:port];ip[:port]" 聚合串 → DDSServerInfo 列表（非法逐字回显原因）；
#   apply_discovery_servers  两路直配串应用到 DomainParticipantQos（CLIENT 模式 + server locator 列表）；
#   ParticipantQosSpec       服务层组装的建点 QoS 输入（XML raw 串 + 两路直配聚合串，字段空=跳过）。
# XML profiles 三级提取链（C++ participantQosFromXml）随 load_cfg 端点后续接线，不在本文件范围。
# 纪律：
#   1. 纯函数无状态，不落任何模块级缓存；
#   2. import fastdds 延迟到函数内——保持 yomk.dds 导入链不加载绑定（get_version 等
#      纯查询路径零开销，契约测试不触碰绑定）；
#   3. 非法直配串必须在建参与者之前失败并逐字回显原因（契约 §3.3 四类错误串【硬】）。
# 差异告知（TCP 直配，对齐口径"行为同 C++，差异仅文档注释"）：
#   C++ applyDiscoveryServers 在 TCP 项非空时自动补注入 TCPv4TransportDescriptor（builtin
#   默认传输集 UDPv4+SHM 不含 TCP）；Python 绑定（Fast-DDS-python 2.6.1）未导出传输描述符
#   类，无法照做——本层照推 TCPv4 locator，建点行为与 C++ 一致；TCP 实际连通待 XML profiles
#   提供 TCPv4 传输（XSD 支持 transport_descriptor type="TCPv4"、绑定已有 load_XML_profiles_file，
#   均已实测）或绑定升级；UDP 直配不受影响。

import socket
from typing import NamedTuple

__all__ = [
    "DDSServerInfo",
    "ParticipantQosSpec",
    "parse_server_locator",
    "apply_discovery_servers",
]

# 直配项端口上限（对齐 C++ kDdsPortMax）
DDS_PORT_MAX = 65535
# 直配项缺省端口（对齐 C++ kDdsDiscoveryDefaultPort，同 ROS_DISCOVERY_SERVER 官方缺省）
DDS_DISCOVERY_DEFAULT_PORT = 11811


class DDSServerInfo(NamedTuple):
    # 直配聚合串单项解析产物（类名对齐 C++ DDSServerInfo，C++ 侧定义于
    # include/dds/YomkDdsPayload.h；Python 侧随解析函数放本文件——fastdds 延迟导入后
    # 本文件无 C++ Payload 头"零 fastdds 依赖"的拆分约束）：ip:port + CLIENT 协议足够
    address: str  # server 监听 IP（"192.168.1.10"）
    port: int     # server 监听端口；缺省项 11811，显式项 1..65535


class ParticipantQosSpec(NamedTuple):
    # 服务层从 XML 缓存与直配串组装后传入 FastDDSNode.set_domain_id（类名沿用 C++
    # yomkdds_xml::ParticipantQosSpec，C++ 侧定义于 src/FastDDSXmlHelper.h）；字段空=跳过该项配置
    xml: str = ""              # 已成功 load 的 XML profiles raw 串；空=未加载，跳过提取链
    udp_server_spec: str = ""  # UDP 发现服务器直配聚合串 "ip[:port];ip[:port]"；空=不直配
    tcp_server_spec: str = ""  # TCP 发现服务器直配聚合串（格式同上，port 为 TCP 监听口）；空=不直配


def _set_ipv4(locator, address):
    # 等价 C++ IPLocator::setIPv4(locator, address)：点分 IPv4 写入 locator.address 前 4 字节。
    # 用 inet_pton（严格 a.b.c.d 完整形式）而非 inet_aton：C++ setIPv4 内部同为 inet_pton，
    # "127.1" 类简写两侧均不认；解析失败静默保持缺省全零 address（C++ 未检查该返回值，
    # 行为逐字对齐：非法 ip 直配建点成功但该 locator 永不连通）。
    try:
        ip_bytes = socket.inet_pton(socket.AF_INET, address)
    except OSError:
        return
    locator.address = tuple(bytearray(ip_bytes + b"\x00" * 12))


def parse_server_locator(spec):
    # 解析发现服务器直配聚合串：分号分隔 "ip[:port]" 项，port 缺省 11811；
    # 空项/空 ip/非纯数字 port/越界 port 均非法（契约 §3.3 四类逐字错误串）。
    # 返回 (DDSServerInfo 列表, "") 或 (None, 逐字原因)；spec 须为 str（调用方保证非 None）。
    items = []
    for item in spec.split(";"):
        if not item:
            # 尾分号/连续分号均产生空项
            return None, "empty server item in serverLocator [" + spec + "]"
        colon = item.find(":")
        address = item if colon < 0 else item[:colon]
        if not address:
            return None, "empty address in serverLocator item [" + item + "]"
        if colon >= 0:
            port_text = item[colon + 1:]
            # C++ find_first_not_of("0123456789") 等价：仅认 ASCII 数字（"1.2.3.4:" 空段同归此类）
            if not port_text or any(c not in "0123456789" for c in port_text):
                return None, "invalid port in serverLocator item [" + item + "]"
            port = int(port_text)
            if port < 1 or port > DDS_PORT_MAX:
                return None, "port out of range [1,65535] in serverLocator item [" + item + "]"
        else:
            port = DDS_DISCOVERY_DEFAULT_PORT
        items.append(DDSServerInfo(address, port))
    return items, ""


def apply_discovery_servers(qos, udp_spec, tcp_spec):
    # 把 UDP/TCP 两路直配串应用到 participant QoS（CLIENT 发现模式 + server locator 列表）。
    # 返回 "" = 成功；非空 = 逐字原因（与 parse_server_locator 同源）。
    # 合并语义对齐 C++：直配覆盖 XML discoveryServersList 打底（直配 > XML > 默认）；
    # 任一 spec 非法整体失败且不改 qos（parse 全通过后才触碰 qos）。
    import fastdds  # 延迟加载：见文件头纪律 2

    udp_items = []
    tcp_items = []
    # 空 spec = 该通道不直配（跳过解析，非错误）；parse_server_locator 本身视空 spec 为非法
    if udp_spec:
        udp_items, err = parse_server_locator(udp_spec)
        if udp_items is None:
            return err
    if tcp_spec:
        tcp_items, err = parse_server_locator(tcp_spec)
        if tcp_items is None:
            return err
    if not udp_items and not tcp_items:
        return ""

    # 3.6.1 client 连 server 仅需 ip:port + CLIENT 协议（对齐 C++ 注释）；
    # CLIENT 模式禁用多播 PDP，发现流量单播直送 server（DS 模式下 server 不校验域号）
    qos.wire_protocol().builtin.discovery_config.discoveryProtocol = fastdds.DiscoveryProtocol_CLIENT
    servers = qos.wire_protocol().builtin.discovery_config.m_DiscoveryServers
    servers.clear()
    for item in udp_items:
        locator = fastdds.Locator_t()
        locator.kind = fastdds.LOCATOR_KIND_UDPv4  # 对齐 C++ Locator 缺省 kind
        _set_ipv4(locator, item.address)
        locator.port = item.port
        servers.push_back(locator)
    for item in tcp_items:
        locator = fastdds.Locator_t()
        # kind 是 Locator 公有成员（对齐 C++ 注释）；TCP 项照推 locator：
        # 差异告知见文件头——绑定缺 TCPv4TransportDescriptor，传输注入待 XML profiles/绑定升级
        locator.kind = fastdds.LOCATOR_KIND_TCPv4
        _set_ipv4(locator, item.address)
        locator.port = item.port
        servers.push_back(locator)
    return ""
