# 使用手册：环境变量与公共配置参考

> **本文档覆盖范围**：YomkDds 全部 6 个 `YOMKDDS_*` 环境变量的作用、缺省求值规则、门控关系与优先级（显式传参 > env 缺省 > 回落值）。各变量的功能语境见对应功能文档：域号与直配见 [../features/discovery-server.md](../features/discovery-server.md)，XML 见 [../features/xml-profiles.md](../features/xml-profiles.md)。

## 一、总览

| 环境变量 | 作用 | 缺省行为 |
|---|---|---|
| `YOMKDDS_DDS_DOMAIN_ID` | 节点域号缺省 | 未设置/非法/越界静默回落 0 |
| `YOMKDDS_USE_DISCOVER_SERVER` | 发现直配总开关 | 未设置/其余取值一律关 |
| `YOMKDDS_UDP_DISCOVER_SERVERS` | UDP 通道直配聚合串原值 | 总开关关闭时忽略 |
| `YOMKDDS_TCP_DISCOVER_SERVERS` | TCP 通道直配聚合串原值 | 总开关关闭时忽略 |
| `YOMKDDS_USE_XML_PROFILE` | XML profiles 自动加载总开关 | 未设置/其余取值一律关 |
| `YOMKDDS_XML_PROFILE_PATH` | XML profiles 路径原值 | 总开关关闭时忽略 |

## 二、逐项说明

### 2.1 YOMKDDS_DDS_DOMAIN_ID

- **消费点**：`CreateNodeRequest` 构造期（`domain_id` 未显式传入时，逐次构造求值）。
- **解析规则**：十进制解析；前导空白与正号可接受（`"+5"`、`" 5"` 生效）；未设置/空串/无数字/尾随非数字/负值/越界（>232）一律静默回落 0，不打印不告警。
- **显式传参直用**：`dds().node(n).domain(d).create()` 的 `d` 不读 env；`domain()` 域号越界由端点校验报错（`domainId [<d>] out of valid range [0,232]`），env 值越界则静默回落 0。

### 2.2 YOMKDDS_USE_DISCOVER_SERVER（总开关）

- **取值**：仅整串 lower 后为 `"true"` 或 `"1"` 时为开（`"True"`/`"TRUE"` 均开）；未设置与其余取值一律关，静默不打印。
- **门控关系**：关闭时 `YOMKDDS_UDP/TCP_DISCOVER_SERVERS` 已设置也**忽略**（取空串 = 不直配）。
- **消费点**：`CreateNodeRequest` 构造期（直配项未显式传入时）。

### 2.3 YOMKDDS_UDP_DISCOVER_SERVERS / YOMKDDS_TCP_DISCOVER_SERVERS

- **格式**：直配聚合串 `"ip[:port];ip[:port]"`（port 缺省 11811，取值 1..65535）。
- **消费点**：总开关开启时取 env 原值（未设置 → 空串）；空串 = 不直配。
- **合法性**：聚合串由建点时校验，非法串显式报错并逐字回显原因（四类错误串），**不会静默退化成多播发现**。
- **显式传参直用**：`udp_ds(loc)` / `tcp_ds(loc)` 传入直用不读 env；两路可同时直配。

### 2.4 YOMKDDS_USE_XML_PROFILE（总开关）

- **取值**：同 2.2（`"true"`/`"1"` 大小写不敏感为开）。
- **门控关系**：关闭时 `YOMKDDS_XML_PROFILE_PATH` 已设置也**忽略**（缺省路径取空串；此时直接调用 `dds().load_cfg()` 会以 `xml path is empty` 失败回显，业务应在开关关闭时跳过调用）。
- **消费点**：`LoadCfgRequest` 构造期（`dds().load_cfg()` 的路径 None 时，逐次构造求值）。

### 2.5 YOMKDDS_XML_PROFILE_PATH

- **格式**：XML profiles 文件路径（相对/绝对均可）。
- **消费点**：总开关开启时取 env 原值（未设置 → 空串）；路径合法性由 `load_cfg` 端点校验（失败逐因回显）。
- **显式传参直用**：`dds().xml(path).load_cfg()` 显式路径不读 env、不经总开关门控。

## 三、优先级与求值时机

```mermaid
flowchart LR
    A["显式传参<br>domain()/udp_ds()/tcp_ds()/xml(path)"] -->|直用不读 env| R["生效"]
    B["env 缺省<br>总开关门控"] -->|总开关开且项未显式传入| R
    C["回落值<br>域号 0 / 不直配 / 路径空串"] -->|env 未设置或非法| R
```

- **优先级**：显式传参 > env 缺省（门控） > 回落值。
- **求值时机**：env 缺省在请求包**构造期逐次求值**（每次构造都重新读 env，进程运行中改 env 对后续构造立即生效）。
- **静默纪律**：env 缺省全部静默——未设置/非法一律回落，不打印不告警；只有显式传入的非法直配串在建点时报错。

## 四、常见问题

| 问题 | 答案 |
|---|---|
| 设置了 `YOMKDDS_UDP_DISCOVER_SERVERS` 但没直配 | 总开关 `YOMKDDS_USE_DISCOVER_SERVER` 未开——两变量必须同时设置 |
| `YOMKDDS_USE_DISCOVER_SERVER=False`（首字母大写） | 开关判定经 lower，`"False"` 判关——只有整串小写 `"true"` 或 `"1"` 为开 |
| 域号设 `"256"` | 越界静默回落 0（不报错）；要显式越界报错须代码传 `domain(256)` |
| XML 路径设置但没加载 | 总开关 `YOMKDDS_USE_XML_PROFILE` 未开，路径 env 被忽略 |
| 运行中改 env 是否生效 | 生效——env 缺省构造期逐次求值，只影响之后新建的节点/装载 |

返回[手册入口](./README.md)。
