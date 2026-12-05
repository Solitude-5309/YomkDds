# FastDDS participant 级直配辅助层。
# 职责：发现服务器直配聚合串的解析与应用 + XML profiles participant QoS 三级提取链——
#   parse_server_locator     "ip[:port];ip[:port]" 聚合串 → DDSServerInfo 列表（非法逐字回显原因）；
#   apply_discovery_servers  两路直配串应用到 DomainParticipantQos（CLIENT 模式 + server locator 列表）；
#   participant_qos_from_xml XML profiles 提取（按节点名 profile → 默认档兑底 → 全落空重置 DEFAULT）；
#   ParticipantQosSpec       服务层组装的建点 QoS 输入（XML raw 串 + 两路直配聚合串，字段空=跳过）。
# 纪律：
#   1. 纯函数无状态，不落任何模块级缓存；
#   2. import fastdds 延迟到函数内——保持 yomk.dds 导入链不加载绑定（get_version 等
#      纯查询路径零开销，服务层测试不触碰绑定）；
#   3. 非法直配串必须在建参与者之前失败并逐字回显原因（四类错误串逐字【硬】）。
# 差异告知（TCP 直配）：
#   内置默认传输集（UDPv4 + SHM）不含 TCPv4，绑定（Fast-DDS-python 2.6.1）未导出
#   传输描述符类，无法为 TCP 项追加 TCPv4 传输——本层照推 TCPv4 locator，建点成功
#   但 TCP 实际连通待 XML profiles 提供 TCPv4 传输（XSD 支持 transport_descriptor
#   type="TCPv4"、绑定已有 load_XML_profiles_file，均已实测）或绑定升级；UDP 直配不受影响。

import socket
from typing import NamedTuple

__all__ = [
    "DDSServerInfo",
    "ParticipantQosSpec",
    "parse_server_locator",
    "apply_discovery_servers",
    "participant_qos_from_xml",
]

# 直配项端口上限
DDS_PORT_MAX = 65535
# 直配项缺省端口（同 ROS_DISCOVERY_SERVER 官方缺省）
DDS_DISCOVERY_DEFAULT_PORT = 11811


class DDSServerInfo(NamedTuple):
    # 直配聚合串单项解析产物：ip:port + CLIENT 协议足够
    address: str  # server 监听 IP（"192.168.1.10"）
    port: int     # server 监听端口；缺省项 11811，显式项 1..65535


class ParticipantQosSpec(NamedTuple):
    # 服务层从 XML 缓存与直配串组装后传入 FastDDSNode.set_domain_id；字段空=跳过该项配置
    xml: str = ""              # 已成功 load 的 XML profiles raw 串；空=未加载，跳过提取链
    udp_server_spec: str = ""  # UDP 发现服务器直配聚合串 "ip[:port];ip[:port]"；空=不直配
    tcp_server_spec: str = ""  # TCP 发现服务器直配聚合串（格式同上，port 为 TCP 监听口）；空=不直配


def _set_ipv4(locator, address):
    # 点分 IPv4 写入 locator.address 前 4 字节。
    # 用 inet_pton（严格 a.b.c.d 完整形式）："127.1" 类简写不认；解析失败静默保持
    # 缺省全零 address——非法 ip 直配建点成功但该 locator 永不连通。
    try:
        ip_bytes = socket.inet_pton(socket.AF_INET, address)
    except OSError:
        return
    locator.address = tuple(bytearray(ip_bytes + b"\x00" * 12))


def parse_server_locator(spec):
    # 解析发现服务器直配聚合串：分号分隔 "ip[:port]" 项，port 缺省 11811；
    # 空项/空 ip/非纯数字 port/越界 port 均非法（四类逐字错误串）。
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
            # 仅认 ASCII 数字（"1.2.3.4:" 空段同归此类）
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
    # 合并语义：直配覆盖 XML discoveryServersList 打底（直配 > XML > 默认）；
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

    # 3.6.1 client 连 server 仅需 ip:port + CLIENT 协议；
    # CLIENT 模式禁用多播 PDP，发现流量单播直送 server（DS 模式下 server 不校验域号）
    qos.wire_protocol().builtin.discovery_config.discoveryProtocol = fastdds.DiscoveryProtocol_CLIENT
    servers = qos.wire_protocol().builtin.discovery_config.m_DiscoveryServers
    servers.clear()
    for item in udp_items:
        locator = fastdds.Locator_t()
        locator.kind = fastdds.LOCATOR_KIND_UDPv4
        _set_ipv4(locator, item.address)
        locator.port = item.port
        servers.push_back(locator)
    for item in tcp_items:
        locator = fastdds.Locator_t()
        # TCP 项照推 locator：差异告知见文件头——绑定缺 TCPv4 传输描述符，
        # 传输注入待 XML profiles/绑定升级
        locator.kind = fastdds.LOCATOR_KIND_TCPv4
        _set_ipv4(locator, item.address)
        locator.port = item.port
        servers.push_back(locator)
    return ""


def participant_qos_from_xml(qos, node_name, xml):
    # XML profiles 三级提取链（对齐公共行为）：按节点名 profile（profile 名 =
    # 节点名，逐字全等；空名跳过按名级——Fast DDS 固定拒绝空 profile 名）→
    # 默认档兑底 → 全落空重置 DEFAULT 底座（非错误路径，无逐字原因回显）。
    # 提取整体填充 qos 含 name，节点名由调用点在提取后最终覆盖（不可被 XML 顶掉）。
    # 返回最终生效的 DomainParticipantQos：命中按名/默认档时为注入后的原 qos
    # 对象；xml 空时原对象直返；全落空时为新 DEFAULT 底座（绑定失败实测不改
    # qos，显式重置兜底对齐公共行为、防部分填充）。
    if not xml:
        return qos
    import fastdds  # 延迟加载：见文件头纪律 2
    factory = fastdds.DomainParticipantFactory.get_instance()
    by_name_ok = False
    if node_name:
        by_name_ok = (factory.get_participant_qos_from_xml(
            xml, qos, node_name) == fastdds.RETCODE_OK)
    if not by_name_ok and factory.get_default_participant_qos_from_xml(
            xml, qos) != fastdds.RETCODE_OK:
        qos = fastdds.DomainParticipantQos()  # 全落空重置 DEFAULT 底座
    return qos
