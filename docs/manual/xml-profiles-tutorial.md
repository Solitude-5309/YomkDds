# 使用手册：XML profiles 配置教程

> **本文档覆盖范围**：用 Fast DDS XML profiles 文件集中配置 YomkDds 节点的发现/传输/QoS——编写一份含具名 profile 与默认档的最小可用 profiles XML、用 `yomk::dds().xml(xmlPath).load_cfg()` 链式 API 加载并检查返回值、验证三级提取链的 profile 命中规则（节点名精确匹配优先、默认档兜底、命中后节点名最后覆盖），以及加载时序红线与失败排障。功能原理与能力边界详见[功能文档](../features/xml-profiles.md)。

## 目标

完成本文档后，你将：

1. 编写一份最小可用的 profiles XML（具名 participant 档 + `is_default_profile="true"` 默认档）；
2. 在任何节点创建之前用 `yomk::dds().load_cfg()` 加载，并正确判错（读 `msg`）；
3. 验证 profile 命中：节点名精确匹配优先、默认档兜底、命中后节点名仍最后覆盖。

## 前提与准备

- 已按 [setup-and-build.md](./setup-and-build.md) 完成编译安装；C++ 工程骨架与 [quick-start.md](./quick-start.md) 相同（`find_package(YomkServer REQUIRED)` + `find_package(YomkDds REQUIRED)`，链接 `YomkDds::YomkDds YomkServer::YomkServer`——本教程示例未使用消息类型，无需 `std_msgs`）；
- 加载语义（[xml-profiles.md](../features/xml-profiles.md) 口径）：`yomk::dds().load_cfg()` 读文件经 `load_XML_profiles_file` 解析校验（返回码显式检查）后缓存，供后续 create_node 的 participant 按**三级提取链**叠加：按节点名 `profile_name` 精确匹配 → `is_default_profile="true"` 默认档兜底（同文件多默认档取首个）→ 均未命中保持默认底座；命中后节点名仍最后覆盖。可配置范围为 participant 级发现/传输/QoS 配置，字段写法经 Fast DDS XML schema 校验；
- 返回值约定：除链式 `loan()`（返回值即借出样本指针，判空即失败判定）外，核心通信链式终结均返回 `yomk::payload::Response`，调用后须判 `status == yomk::payload::ResStatus::Succeeded`，失败时读 `msg` 获取错误信息。

## 分步操作

### 第 1 步：编写 profiles XML

新建 `profiles.xml`，包含两种命中形态：一个 `profile_name` 与节点名对应的具名档，一个 `is_default_profile="true"` 的默认档兜底（字段写法与 [xml-profiles.md](../features/xml-profiles.md) 示例同源，本文不展开该功能文档之外的 Fast DDS 配置项细节）：

```xml
<?xml version="1.0" encoding="UTF-8" ?>
<profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
    <!-- 具名档：创建名为 xml_node 的节点时精确命中 -->
    <participant profile_name="xml_node" is_default_profile="false">
        <rtps>
            <builtin>
                <discovery_config>
                    <leaseDuration>
                        <sec>120</sec>
                    </leaseDuration>
                </discovery_config>
            </builtin>
        </rtps>
    </participant>
    <!-- 默认档：具名档未命中的其余节点兜底命中 -->
    <participant profile_name="default_participant" is_default_profile="true">
        <rtps>
            <builtin>
                <discovery_config>
                    <leaseDuration>
                        <sec>60</sec>
                    </leaseDuration>
                </discovery_config>
            </builtin>
        </rtps>
    </participant>
</profiles>
```

要点：同一文件可共存多档；同文件多个默认档只取首个，避免写多个 `is_default_profile="true"`。

> 提示：本节示例沿用运行时习惯的 `<profiles xmlns=".../fastRTPS_Profiles">` 根形态（Fast DDS 运行时可加载）；若需通过 `fastdds xml validate` 的 XSD 校验，用下文「场景扩展」一节的 `<dds xmlns="http://www.eprosima.com">` 根形态（两种运行时均生效）。

### 第 2 步：load_cfg 链式加载并检查返回值

链式的两种形态（[xml-profiles.md](../features/xml-profiles.md) 原文）：

```cpp
yomk::dds().xml("/path/to/profiles.xml").load_cfg();   // 形态 1：显式路径；必须在任何节点创建之前调用！
yomk::dds().load_cfg();                          // 形态 2：无参缺省，读下方两环境变量（总开关+路径）
```

形态 2 依赖的双环境变量（进程级，无需改代码）：

```bash
export YOMKDDS_USE_XML_PROFILE=true
export YOMKDDS_XML_PROFILE_PATH="/path/to/profiles.xml"
```

- 总开关 `YOMKDDS_USE_XML_PROFILE` 默认 `false`，`true`/`1` 视为开启（大小写不敏感；未设置/空/`false`/`0`/其余任意值关闭）；路径 `YOMKDDS_XML_PROFILE_PATH` 默认空，相对/绝对均可；
- 开关开启时无参形态自动取该路径（显式传参覆盖 env 缺省）；路径空静默不加载；路径不存在/文件为空/格式非法失败回显不静默降级；
- `yomkdds` CLI 与该双环境变量对齐：启动时无则创建默认值并幂等写入 `~/.bashrc`（仅可见性，行为同未设置），且各子命令创建调试/bag 节点前自动加载（开关关闭或路径空行为不变），适合容器/CI 批量注入。

验证加载与命中（把第 1 步的 XML 路径替换为实际路径）：

```cpp
#include <yomk/dds/YomkDdsAPI.h>
#include <yomk/server/YomkServerApi.h>
#include <yomk/log/YomkLoggerApi.h>

using namespace yomk;

int main()
{
    yomk::server().init();
    yomk::server().srv<YomkDdsHandler>().create();
    // 查看版本（链式 version() 返回 Response，解包/打印由调用方处理）
    auto vresp = yomk::dds().version();
    if (vresp.status == yomk::payload::ResStatus::Succeeded)
    {
        auto ver = yomk::msgs::unpack<yomk::msgs::String>(vresp.data);
        if (ver) { yomk::log().tag("YomkDdsHandler").info(ver->d); }
    }

    // 1. 加载 XML profiles——必须在任何节点创建之前调用！
    auto resp = yomk::dds().xml("/path/to/profiles.xml").load_cfg();
    if (resp.status != yomk::payload::ResStatus::Succeeded)
    {
        yomk::log().tag("XmlProfilesDemo").error("load xml failed: ", resp.msg);
        return 1;
    }

    // 2. 创建节点：xml_node 精确命中具名档；other_node 具名档无匹配走默认档兜底
    resp = yomk::dds().node("xml_node").domain(0).create();
    if (resp.status != yomk::payload::ResStatus::Succeeded)
    {
        yomk::log().tag("XmlProfilesDemo").error("create xml_node failed: ", resp.msg);
        return 1;
    }

    resp = yomk::dds().node("other_node").domain(0).create();
    if (resp.status != yomk::payload::ResStatus::Succeeded)
    {
        yomk::log().tag("XmlProfilesDemo").error("create other_node failed: ", resp.msg);
        yomk::dds().node("xml_node").remove();
        return 1;
    }

    // 3. 退出前删除节点（判错此处从略，正式代码建议逐端点判断）
    yomk::dds().node("xml_node").remove();
    yomk::dds().node("other_node").remove();
    return 0;
}
```

编译运行（工程 CMake 同 quick-start 第 1 步，目标名可换为 `xml_profiles_demo`）：

```bash
cmake -B build -DCMAKE_PREFIX_PATH="$YOMK_PREFIX_PATH"
cmake --build build
./build/xml_profiles_demo
```

### 第 3 步：验证 profile 命中

按三级提取链逐项核对：

1. **具名档精确匹配优先**：节点名 `xml_node` 与 XML 中 `profile_name="xml_node"` 精确匹配，命中具名档；
2. **默认档兜底**：节点名 `other_node` 在具名档中无匹配，命中 `is_default_profile="true"` 的默认档；若 XML 未写默认档，则保持默认底座（即不叠加任何 XML 配置）；
3. **命中后节点名仍最后覆盖**：命中 profile 只提取 participant 的发现/传输/QoS 配置，participant 最终仍以 `yomk::dds().node(...)` 传入的节点名命名——`xml_node` 节点的名字不会变成 profile 的 `profile_name` 以外的东西，`other_node` 也不会因命中默认档而改名。

命中效果的观察方式：

- 加载与建节点均返回 `yomk::payload::ResStatus::Succeeded` 是命中生效的前提（任何一步失败都会回显，见「常见错误与排障」）；
- 若 XML 配置了可观察的端点 QoS 项，可用 `yomkdds topic info <主题名> -v` 的逐端点 QoS 详情段对照（CLI 用法见 [cli-observe-handbook.md](./cli-observe-handbook.md)）。

### 时序红线（务必遵守）

- **必须在任何节点创建之前调用**：participant 的发现配置/传输/QoS 在创建时固化——先 `yomk::dds().load_cfg()` 再 `yomk::dds().node(...).create()`；
- 节点创建后加载仅影响后续新建实体，**对已建节点不生效**；
- 再次调用以**最新成功文件整体替换**（注意：替换同样只影响之后新建的节点）。

## 预期输出

- 程序启动先打印版本号（`yomk::dds().version()` 解包后经 `yomk::log()` 输出）；
- `yomk::dds().load_cfg()` 成功返回 `yomk::payload::ResStatus::Succeeded`，无额外打印；
- 两次 `yomk::dds().node(...).create()` 均返回 `yomk::payload::ResStatus::Succeeded`（框架日志前缀以实际环境为准）；两个节点按各自命中的档运行——本示例的 leaseDuration 数值差异不产生可见打印，命中效果体现在 participant 配置上（观察方式见第 3 步）；
- 失败路径示例：把路径改成不存在的文件重跑，程序打印 `load xml failed: <msg 携原因与返回码>` 后以退出码 1 退出（失败回显，不静默降级）。

## 常见错误与排障

| 现象 | 原因与处理 |
|---|---|
| `yomk::dds().load_cfg()` 返回错误，`msg` 携原因与返回码 | 三类失败：路径不存在/文件为空/格式非法——核对路径（相对/绝对均可）与文件内容，确认 XML 经 Fast DDS XML schema 校验合法后重试 |
| 形态 2 无参加载报 `xml path is empty` | 总开关 `YOMKDDS_USE_XML_PROFILE` 关闭时路径变量被忽略恒空（服务端报 `xml path is empty`）——先 `export YOMKDDS_USE_XML_PROFILE=true` 再设置 `YOMKDDS_XML_PROFILE_PATH` |
| 「改了 XML 不生效」 | 时序原因：节点创建后才加载——participant 的发现配置/传输/QoS 在创建时固化，对已建节点不生效，仅影响后续新建实体；把 `yomk::dds().load_cfg()` 挪到第一个 `yomk::dds().node(...).create()` 之前，或删除相关节点后重建 |
| 具名档没命中、走了默认档 | 三级提取链第一级按节点名 `profile_name` **精确匹配**——检查 XML 的 `profile_name` 与 `yomk::dds().node(...)` 首参是否逐字节一致 |
| 想让多个节点共用不同配置却只命中同一档 | 同文件多默认档只取首个：需要差异化配置时为每个节点写独立具名档（`profile_name` 等于节点名），默认档只作兜底 |
| 节点名与预期不符 | 命中后节点名仍最后覆盖：profile 只提供 participant 配置，participant 仍以 `yomk::dds().node(...)` 传入的节点名命名，属正常 |
| `TRANSPORT_UDPV4 Error: All whitelist interfaces were filtered out` | `interfaceWhiteList` 的 IP 不在本机任何网卡上——多机部署时每台机器写的是自己的 IP，粘了别人的文件会出现此错；改正为本机 IP 后重试。此错误下 participant 仍可创建，但 UDP 传输被丢弃，同机仅剩 SHM 可通信，跨机不通 |

## 场景扩展：多网卡与多机通信（传输描述符 + 静态单播发现）

典型痛点：多网卡机器上多播路由歧义（PDP 多播从"错误"网卡发出/进入，发现时好时坏），或跨网段部署时多播根本不可达。解决方案是把发现从多播改为**静态单播 initialPeersList**，并用 `interfaceWhiteList` 把 UDP 传输钉在指定网卡上——两者都经 XML profiles 下发，业务代码零改动。

### 方案 XML（每台机器一份，`interfaceWhiteList` 写自身 IP）

```xml
<?xml version="1.0" encoding="UTF-8"?>
<dds>
  <profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
    <transport_descriptors>
      <transport_descriptor>
        <transport_id>UDPv4_transport</transport_id>
        <type>UDPv4</type>
        <!-- 大缓冲需内核放行，否则被钳制为 net.core.rmem_max（默认 208KB）且静默回落：
             sudo sysctl -w net.core.rmem_max=10388608 net.core.wmem_max=10388608 -->
        <sendBufferSize>10388608</sendBufferSize>
        <receiveBufferSize>10388608</receiveBufferSize>
        <!-- 多网卡时锁本机网卡（每台机器写自己的 IP，非五台共用）；单网卡可整段删掉 -->
        <interfaceWhiteList>
          <address>192.168.100.101</address>
        </interfaceWhiteList>
      </transport_descriptor>

      <transport_descriptor>
        <transport_id>SHM_transport</transport_id>
        <type>SHM</type>
        <segment_size>8388608</segment_size>
        <port_queue_capacity>1024</port_queue_capacity>
      </transport_descriptor>
    </transport_descriptors>

    <participant profile_name="participant_profile" is_default_profile="true">
      <rtps>
        <useBuiltinTransports>false</useBuiltinTransports>
        <userTransports>
          <transport_id>SHM_transport</transport_id>
          <transport_id>UDPv4_transport</transport_id>
        </userTransports>
        <builtin>
          <!-- 静态单播发现：列全部节点 IP（含自己，无害）。
               不写 port：由运行时按 domain 自动推导（7400+250×domain），一份配置全域通用 -->
          <initialPeersList>
            <locator><udpv4><address>192.168.100.101</address></udpv4></locator>
            <locator><udpv4><address>192.168.100.102</address></udpv4></locator>
            <locator><udpv4><address>192.168.100.103</address></udpv4></locator>
            <locator><udpv4><address>192.168.100.104</address></udpv4></locator>
            <locator><udpv4><address>192.168.100.105</address></udpv4></locator>
          </initialPeersList>
        </builtin>
      </rtps>
    </participant>
  </profiles>
</dds>
```

配置要点：

| 配置项 | 说明 |
|---|---|
| `interfaceWhiteList` | **每台机器写自己的网卡 IP**（上例 `101` 是 101 这台机器的文件），不是五台共用一份；白名单同时约束发现与数据通道，多网卡歧义即被消除 |
| `initialPeersList` 不写 port | **推荐不写**：运行时按 domain 自动推导端口（公式 `7400 + 250×domain`），一份配置全域通用；显式写 port（如 7400）会把发现钉死到特定 domain，换 domain 即失效 |
| `useBuiltinTransports=false` + `userTransports` | 关闭内置传输（含 LARGE_DATA），`SHM` 在前 `UDPv4` 在后——顺序即优先级，同机走共享内存、跨机走 UDP |
| `sendBufferSize/receiveBufferSize` | 大缓冲需内核放行：`sudo sysctl -w net.core.rmem_max=10388608 net.core.wmem_max=10388608`（持久化写入 `/etc/sysctl.conf`），默认值 208KB 时被内核钳制且 Fast DDS 静默回落 |
| `segment_size` | SHM 段大小需 ≥ 单条消息最大尺寸；SHM 天然限本机，不受白名单影响 |
| 命名空间写法 | `xmlns` 置于 `<profiles>`（本文原样）运行时加载成功；注：`fastdds xml validate` 的 XSD 校验器比运行时严格，会拒绝此写法——以运行时为准，校验器仅作参考 |

### 部署与验证

1. 每台机器部署一份上述文件（`interfaceWhiteList` 各写自身 IP），保存为如 `/etc/yomk/multi_nic.xml`；
2. 业务进程在**首次创建节点前**调用 `yomk::dds().xml(path).load_cfg()`（链式终结点，不调用整条链不执行）；不想改代码时可配合双环境变量用无参形态，或直接用 `yomkdds` CLI（子命令创建节点前自动 load_cfg）：

```bash
export YOMKDDS_USE_XML_PROFILE=true
export YOMKDDS_XML_PROFILE_PATH=/etc/yomk/multi_nic.xml
```

3. 验证载体：两台机器各跑一个业务进程（或 `yomkdds topic print/pub`）互通即配置生效；**勿以示例程序为验证载体**——示例不含 load_cfg 调用，XML 对其不生效；加载失败的回显与排障见上文「常见错误与排障」首行。

## 场景扩展：发现服务器模式（1 SERVER + N CLIENT 的多机发现）

多机部署的第二种方案：一台机器跑发现服务器（SERVER），其余全部作为 CLIENT 直连。相比上一节的静态单播 initialPeersList，DS 模式新增/变更节点无需修改其余机器的配置文件，扩展性更好。

### 方案 XML（SERVER 与 CLIENT 各一份；两处写法必须按本文，原因见「配置要点」）

**SERVER（192.168.100.101）**：`metatrafficUnicastLocatorList` 必须写在 `<builtin>` 下、与 `discovery_config` **平级**——放在 `discovery_config` 内部会加载失败（报 `Invalid element found into 'discoverySettingsType'`），即使个别版本不报错，server 也会监听缺省端口而非 11811：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<dds>
  <profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
    <transport_descriptors>
      <transport_descriptor>
        <transport_id>UDPv4_transport</transport_id>
        <type>UDPv4</type>
        <sendBufferSize>10388608</sendBufferSize>
        <receiveBufferSize>10388608</receiveBufferSize>
        <interfaceWhiteList>
          <address>192.168.100.101</address>
        </interfaceWhiteList>
      </transport_descriptor>

      <transport_descriptor>
        <transport_id>SHM_transport</transport_id>
        <type>SHM</type>
        <segment_size>8388608</segment_size>
        <port_queue_capacity>1024</port_queue_capacity>
      </transport_descriptor>
    </transport_descriptors>
    <participant profile_name="server_profile" is_default_profile="true">
      <rtps>
        <useBuiltinTransports>false</useBuiltinTransports>
        <userTransports>
          <transport_id>SHM_transport</transport_id>
          <transport_id>UDPv4_transport</transport_id>
        </userTransports>
        <builtin>
          <discovery_config>
            <discoveryProtocol>SERVER</discoveryProtocol>
          </discovery_config>
          <metatrafficUnicastLocatorList>
            <locator>
              <udpv4>
                <address>192.168.100.101</address>
                <port>11811</port>
              </udpv4>
            </locator>
          </metatrafficUnicastLocatorList>
        </builtin>
      </rtps>
    </participant>
  </profiles>
</dds>
```

**CLIENT（192.168.100.102 / .103，各一份、传输块与白名单写各自 IP）**：`discoveryServersList` 内**直接写 `<locator>`**——不要用 `<RemoteServer prefix=...>` 包装（该写法加载即失败，报 `Node 'discoveryServersList' without content`）。serverId 由 locator 在列表中的下标隐含，无需配置 GUID 前缀：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<dds>
  <profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
    <transport_descriptors>
      <transport_descriptor>
        <transport_id>UDPv4_transport</transport_id>
        <type>UDPv4</type>
        <sendBufferSize>10388608</sendBufferSize>
        <receiveBufferSize>10388608</receiveBufferSize>
        <interfaceWhiteList>
          <address>192.168.100.102</address>
        </interfaceWhiteList>
      </transport_descriptor>

      <transport_descriptor>
        <transport_id>SHM_transport</transport_id>
        <type>SHM</type>
        <segment_size>8388608</segment_size>
        <port_queue_capacity>1024</port_queue_capacity>
      </transport_descriptor>
    </transport_descriptors>
    <participant profile_name="client_profile" is_default_profile="true">
      <rtps>
        <useBuiltinTransports>false</useBuiltinTransports>
        <builtin>
          <discovery_config>
            <discoveryProtocol>CLIENT</discoveryProtocol>
            <discoveryServersList>
              <locator>
                <udpv4>
                  <address>192.168.100.101</address>
                  <port>11811</port>
                </udpv4>
              </locator>
            </discoveryServersList>
          </discovery_config>
        </builtin>
      </rtps>
    </participant>
  </profiles>
</dds>
```

### 启动 server 进程

XML 只是 CLIENT/SERVER 参与者的配置载体，server 进程本身用官方 CLI 拉起，`-i` 必须**等于 client 侧列表的下标**（第一条 locator 对应 serverId 0）：

```bash
# 192.168.100.101 上（后台常驻）
fastdds discovery -i 0 -l 192.168.100.101 -p 11811
# server 的 GUID prefix 由 -i 自动生成（44.53.<serverId>.5f...），client 按下标隐含，无需配置
# 即 "DS" + serverId + "_EPROSIMA"；client 按列表下标隐含该前缀，无需配置
```

### 配置要点

| 配置项 | 说明 |
|---|---|
| SERVER 的 locator 放置 | `metatrafficUnicastLocatorList` 放 `discovery_config` **内部**时运行时静默忽略 + XSD 拒绝——必须移到 `<builtin>` 下与 `discovery_config` 平级 |
| `discoveryServersList` | 直接写 `<locator>`；`<RemoteServer prefix=...>` 包装会加载失败（报 `Node 'discoveryServersList' without content`），serverId 由列表下标隐含 |
| serverId 对应 | server `-i <N>` ↔ client 列表第 N 项（0 起）；server 前缀自动生成为 `44.53.<N>.5f...`，与 YomkDds 直配（仅 IP:port，按下标）同一约定 |
| SERVER locator 放置 | `metatrafficUnicastLocatorList` 必须在 `<builtin>` 下与 `discovery_config` 平级——放 `discovery_config` 内部会加载失败（报 `Invalid element found into 'discoverySettingsType'`），且该标签被忽略时 server 会监听缺省端口 |

### YomkDds 集成边界与推荐

- YomkDds 用户**优先用直配**（环境变量下 serverLocator 串 `IP:port`，免 GUID、免 XML，语义与本节 direct locator 完全一致），流程见 [discovery-server-tutorial.md](./discovery-server-tutorial.md)；该路径已被十编译器全量测试覆盖
- XML 的 DS 配置适合"多节点共用一份文件化配置"的场景；与直配同时设置时，**直配覆盖 XML 的 `discoveryServersList`**（合并语义见 [discovery-server.md](../features/discovery-server.md)）
- XML 经 `yomk::dds().xml(path).load_cfg()`（或环境变量 + 无参 `load_cfg()`）加载；`load_cfg` 是链式终结点，不调用即整条链不执行——示例程序不含 load_cfg 调用，验证 XML 请勿以示例进程为载体


## 延伸阅读

- [../features/xml-profiles.md](../features/xml-profiles.md)——三级提取链、重复调用替换语义与能力边界的完整说明
- [./discovery-server-tutorial.md](./discovery-server-tutorial.md)——XML 打底与发现服务器直配的组合（直配 server 项覆盖 XML `discoveryServersList`）
- [./env-vars-reference.md](./env-vars-reference.md)——`YOMKDDS_USE_XML_PROFILE`/`YOMKDDS_XML_PROFILE_PATH` 等环境变量总参考
