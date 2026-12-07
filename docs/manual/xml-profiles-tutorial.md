# 使用手册：XML profiles 配置教程

> **本文档覆盖范围**：编写 participant profiles XML、经 `load_cfg` 端点装载、验证 profile 命中（按节点名 / 默认档），以及 XML 与发现直配的叠加行为。提取链契约见 [../features/xml-profiles.md](../features/xml-profiles.md)；环境变量速查见 [env-vars-reference.md](./env-vars-reference.md)。

## 目标

完成本文档后，你将：

1. 编写一个含「按节点名 profile + 默认档」的 profiles XML；
2. 用显式路径与环境变量两种方式装载，并验证节点命中了对应 profile；
3. 理解 TCPv4 传输经由 XML 装载（TCP 直配连通的前提）。

## 前提与准备

- 已按 [quick-start.md](./quick-start.md) 跑通发布订阅；
- XML 装载须在**建点前**调用（成功仅证明文件可解析，profiles 在建点时叠加）；
- profile 名与节点名**逐字全等**才命中按名级。

## 分步操作

### 第 1 步：编写 profiles XML

创建 `my_profiles.xml`：

```xml
<?xml version="1.0" encoding="UTF-8" ?>
<dds xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
    <profiles>
        <!-- 按节点名 profile：profile_name 必须与节点名逐字全等 -->
        <participant profile_name="my_node" is_default_profile="false">
            <rtps>
                <userData>
                </userData>
                <builtin>
                    <discovery_config>
                        <!-- 可选：XML 侧 discoveryServersList 打底（直配串覆盖它） -->
                    </discovery_config>
                </builtin>
            </rtps>
        </participant>

        <!-- TCPv4 传输描述符（TCP 直配实际连通的前提，见第 4 步） -->
        <transport_descriptors>
            <transport_descriptor>
                <transport_id>tcp_transport</transport_id>
                <type>TCPv4</type>
            </transport_descriptor>
        </transport_descriptors>

        <!-- 默认档：按名未命中的节点兜底（is_default_profile="true"） -->
        <participant profile_name="default_participant" is_default_profile="true">
            <rtps>
                <userTransports>
                    <transport_id>tcp_transport</transport_id>
                </userTransports>
                <useBuiltinTransports>false</useBuiltinTransports>
            </rtps>
        </participant>
    </profiles>
</dds>
```

要点：`participant profile_name` 是按名匹配的锚点；`transport_descriptors` 是独立于 participant 的顶层段。

### 第 2 步：显式路径装载

```python
resp = dds().xml("/path/to/my_profiles.xml").load_cfg()
# 成功 msg == "ok"；此后建点自动按三级提取链打底
dds().node("my_node").create()      # 命中 profile_name="my_node"
```

### 第 3 步：环境变量装载（缺省路径形态）

```bash
export YOMKDDS_USE_XML_PROFILE=true
export YOMKDDS_XML_PROFILE_PATH=/path/to/my_profiles.xml
```

```python
dds().load_cfg()    # 路径 None 构造期经总开关门控读 YOMKDDS_XML_PROFILE_PATH
```

### 第 4 步：验证 profile 命中

命中验证以行为为准（建点成功且 XML 侧配置生效）：

- 给 `my_node` 的 profile 配置一个可观察项（如 TCPv4 传输 + `useBuiltinTransports=false`），建点后 TCP 场景连通即命中；
- 换一个未出现在 XML 中的节点名建点——走默认档兜底（同样生效），说明三级链第 2 级工作正常；
- XML 中两者皆无时建点走 DEFAULT 底座（第 3 级，非错误路径）。

### 第 5 步：TCP 直配的 XML 补救（可选）

TCP 直配当前建点成功但实际连通需 XML 提供 TCPv4 传输——按第 1 步加入 `transport_descriptors`（type=`TCPv4`）并在 participant 中引用，`load_cfg` 装载后再做 TCP 直配建点即可连通。

## 预期输出

- `load_cfg` 成功：`resp.status == Succeeded` 且 `msg == "ok"`，日志输出 `xml profiles [<path>] loaded`；
- 失败逐因回显（`xml path is empty` / `xml file [<path>] not readable` / `xml file [<path>] is empty` / `load_XML_profiles_file [<path>] failed, rc=<rc>`）；
- 再次成功装载**整体替换**缓存——改 XML 后重跑 `load_cfg` 即对后续建点生效（已建节点不变）。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| `load_XML_profiles_file [...] failed, rc=<rc>` | XML 结构非法（XSD 校验不过）——对照官方错误码 rc 排查标签层级 |
| profile 配置没生效 | profile_name 与节点名不逐字全等，静默落默认档兜底——先核对名字；确认 load_cfg 在建点**之前** |
| `load_cfg` 报 `xml path is empty` | 总开关 `YOMKDDS_USE_XML_PROFILE` 未开——缺省路径被门控取空串；先 `export YOMKDDS_USE_XML_PROFILE=true`（或改用 `dds().xml(path).load_cfg()` 显式路径形态） |
| TCP 直配建点成功但不通 | XML 未提供 TCPv4 传输——按第 5 步补 transport_descriptors |
| 已建节点想换配置 | 提取链只作用于建点时——删除节点重新创建 |
| 相对路径找不到文件 | `xml()` 路径相对/绝对均可，相对以进程工作目录为基准 |

## 延伸阅读

- 三级提取链契约：[../features/xml-profiles.md](../features/xml-profiles.md)
- 直配与 XML 的叠加优先级：[../features/discovery-server.md](../features/discovery-server.md)

返回[手册入口](./README.md)。
