# 功能文档：XML profiles 配置（load_cfg 与三级提取链）

> **本文档覆盖范围**：`/load_cfg` 端点的加载语义（校验链与 raw 串缓存）、建点时 participant QoS 三级提取链的提取顺序与兜底行为、XML 与发现服务器直配的叠加关系、XML 路径环境变量缺省。XML 实操与 profiles 编写见手册 [xml-profiles-tutorial.md](../manual/xml-profiles-tutorial.md)；TCPv4 传输经由 XML 装载的差异告知主责在 [discovery-server.md](./discovery-server.md)。

## 一、功能定位

Fast DDS 支持 XML profiles 集中配置 participant 的 QoS/传输/发现。YomkDds 以 `/load_cfg` 端点加载 XML 文件并缓存 raw 串，后续**建点时**按三级提取链把 participant profile 打底到新建节点上，实现「一个 XML 管多个节点」的集中配置。实现层为 `FastDDSXmlHelper`（纯函数无状态，`import fastdds` 延迟到函数内）。

```mermaid
flowchart LR
    X["XML profiles 文件"] -->|load_cfg<br>解析校验+缓存 raw 串| C["XML 缓存<br>（再次成功整体替换）"]
    C -->|建点时| L["三级提取链"]
    L --> L1["1. 按节点名 profile<br>（profile 名 = 节点名，逐字全等）"]
    L1 -->|未命中| L2["2. 默认档兜底"]
    L2 -->|未命中| L3["3. 全落空重置 DEFAULT 底座"]
    L1 --> Q["DomainParticipantQos<br>（节点名由调用点提取后最终覆盖）"]
    L2 --> Q
    L3 --> Q
```

## 二、能力清单

| 能力 | 入口 | 说明 |
|---|---|---|
| 加载 XML（缺省路径） | `dds().load_cfg()` | 路径 None 构造期经总开关 `YOMKDDS_USE_XML_PROFILE` 门控读 `YOMKDDS_XML_PROFILE_PATH` |
| 加载 XML（显式路径） | `dds().xml(path).load_cfg()` | 路径直用不读 env（相对/绝对均可） |
| 三级提取链 | 建点时自动消费缓存 | 按节点名 profile → 默认档兜底 → 全落空重置 DEFAULT |
| 直配串叠加 | 建点链 `udp_ds()/tcp_ds()` | 直配覆盖 XML discoveryServersList（直配 > XML > 默认） |

## 三、使用方式概述

```python
# 形态一：显式路径（建点前调用）
dds().xml("/path/to/profiles.xml").load_cfg()

# 形态二：env 缺省路径（总开关 YOMKDDS_USE_XML_PROFILE=true 时读 YOMKDDS_XML_PROFILE_PATH）
dds().load_cfg()

# 加载后创建的节点自动按三级提取链打底（节点名匹配 profile）
dds().node("my_node").create()
```

统一请求形态：

```python
from yomk.msgs.dds import LoadCfgRequest
from yomk.url.dds import LOAD_CFG

server().url(LOAD_CFG).msg(LoadCfgRequest(xml_path="/path/to/profiles.xml")).request()
```

## 四、参数与约束

### 4.1 load_cfg 校验链（逐因回显）

| 步骤 | 失败 msg（逐字） |
|---|---|
| 路径空 | `xml path is empty` |
| 文件不可读 | `xml file [<path>] not readable` |
| 文件为空 | `xml file [<path>] is empty` |
| `load_XML_profiles_file` 失败 | `load_XML_profiles_file [<path>] failed, rc=<rc 整值>`（便于对照官方错误码） |

- **须建点前调用**；成功仅证明文件可解析并缓存 raw 串，profiles 在后续建点时叠加。
- 再次成功调用**整体替换**缓存。
- env 缺省（`dds().load_cfg()`）：总开关仅 `"true"`/`"1"`（大小写不敏感）为开；**关闭时缺省路径取空串，直接调用会以 `xml path is empty` 失败回显**——业务代码应在调用前按开关状态自行决定是否调用（总开关关闭或路径为空时跳过 load_cfg，不报错）。

### 4.2 三级提取链（participant_qos_from_xml）

1. **按节点名 profile**：profile 名 = 节点名，逐字全等；空节点名跳过按名级（Fast DDS 固定拒绝空 profile 名）。
2. **默认档兜底**：按名未命中时取 XML 默认 participant 档。
3. **全落空重置 DEFAULT 底座**：两级都未命中时重置为绑定 DEFAULT 底座（非错误路径，无逐字原因回显；绑定失败实测不改 qos，显式重置兜底对齐公共行为、防部分填充）。

- 提取整体填充 qos 含 name；**节点名由调用点在提取后最终覆盖**（不可被 XML 顶掉）。
- XML raw 串为空时跳过提取链（qos 原对象直返）。

### 4.3 与直配的叠加

直配串（`udp_ds()/tcp_ds()`）应用于 participant QoS 在 XML 提取之后：**直配覆盖 XML `discoveryServersList` 打底（直配 > XML > 默认）**；XML 可同时提供 TCPv4 传输描述符（TCP 直配连通的前提，见 [discovery-server.md](./discovery-server.md)）。

## 五、错误与边界行为

- `load_cfg` 失败不影响已有节点与缓存（校验链前置，缓存只在成功后整体替换）。
- profile 名与节点名不逐字全等 → 按名级静默未命中，进入默认档兜底（无提示；排障先核对 profile 名）。
- XML 结构不合法（不符合 Fast DDS XSD，如标签层级错误）由 `load_XML_profiles_file` 以非 OK rc 回显（rc 整值便于对照官方错误码）。
- 建点侧无 XML 缓存（未加载或总开关关闭）= 不打底，完全用绑定默认底座 + 显式 QoS。

## 六、与其他功能的关系

- **发现服务器**：XML 是 TCP 直配连通的前提（TCPv4 传输），主责差异告知见 [discovery-server.md](./discovery-server.md)。
- **QoS**：XML 打底的是 participant 级 QoS，端点级 QoS 见 [qos-profiles.md](./qos-profiles.md)。
- **节点创建**：提取链在建点链路内自动执行，见 [core-communication.md](./core-communication.md)。

## 七、教程链接

- 编写 profiles XML、加载与验证 profile 命中：[xml-profiles-tutorial.md](../manual/xml-profiles-tutorial.md)

返回[功能文档入口](./README.md)。
