# /YomkDdsHandler/* YomkDds 核心通信 URL 常量。yomk.url 为纯命名空间层（与
# yomk.msgs 同构，无 __init__）：扩展自带 yomk/url/dds/ 叶子子包即可并入框架
# 常量池，与 yomk/url/ctx 等平级共存。
#
# 常量命名总则：归组于 yomk.url.dds 子命名空间，不带 dds 前缀。
#
# 使用方式（推荐优先）：dds 域 builder（dds().version() 等）为模块自有便捷入口，
# 统一请求形态（server 域链式，屏蔽 URL 之下的路由细节）：
#   server().url(GET_VERSION).msg(None).request()
#
# 端点登记进度（9 端点清单，每步一个接口）：
#   [x] GET_VERSION —— 版本查询：纯查询不碰 DDS，忽略载荷；data 位为 "YomkDds v<版本>" 字符串
#   [x] LOAD_CFG —— 加载 XML profiles：LoadCfgRequest；data 位无负载，成功 msg
#   [x] CREATE_NODE —— 创建节点：CreateNodeRequest；data 位无负载，成功 msg
#   [x] DELETE_NODE —— 按名称删除节点：String 包（节点名在 value 字段）；data 位无负载，成功 msg
#   [x] CREATE_PUB_TOPIC —— 注册发布主题：CreatePubTopicRequest；data 位无负载，成功 msg
#   [x] CREATE_SUB_TOPIC —— 注册订阅主题：CreateSubTopicRequest；data 位无负载，成功 msg
#   [x] PUBLISH —— 发布一条消息：PublishRequest；data 位无负载，成功 msg
#   [x] LOAN —— 借出发布缓冲：LoanRequest；data 位负载 LoanSample 包，失败 msg
#   [x] RETURN_LOAN —— 归还未发布的借出缓冲：ReturnLoanRequest；data 位无负载，成功 msg
__all__ = [
    "GET_VERSION",
    "LOAD_CFG",
    "LOAD_CFG_DESC",
    "CREATE_NODE",
    "CREATE_NODE_DESC",
    "DELETE_NODE",
    "DELETE_NODE_DESC",
    "CREATE_PUB_TOPIC",
    "CREATE_PUB_TOPIC_DESC",
    "CREATE_SUB_TOPIC",
    "CREATE_SUB_TOPIC_DESC",
    "PUBLISH",
    "PUBLISH_DESC",
    "LOAN",
    "LOAN_DESC",
    "RETURN_LOAN",
    "RETURN_LOAN_DESC",
]

GET_VERSION = "/YomkDdsHandler/get_version"
LOAD_CFG = "/YomkDdsHandler/load_cfg"
CREATE_NODE = "/YomkDdsHandler/create_node"
DELETE_NODE = "/YomkDdsHandler/delete_node"
CREATE_PUB_TOPIC = "/YomkDdsHandler/create_pub_topic"
CREATE_SUB_TOPIC = "/YomkDdsHandler/create_sub_topic"
PUBLISH = "/YomkDdsHandler/publish"
LOAN = "/YomkDdsHandler/loan"
RETURN_LOAN = "/YomkDdsHandler/return_loan"

# 语义描述常量：五章节块，与上方 URL 常量一一对应（install_func 第四参引用；
# 格式惯例见 skills/yomkserverpy-modular/reference.md「install_func / weakFunc」；
# Inputs 字段名按载荷 snake_case；Notes 段错误串与端点实际回显文本一致）。
LOAD_CFG_DESC = """
# Overview
加载 Fast DDS XML profiles 文件并缓存 raw 串（节点层 QoS 提取链吃 raw 串而非文件路径）；再次成功调用整体替换缓存。

# Inputs
LoadCfgRequest：xml_path（文件路径，相对/绝对均可，None 构造期经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步阻塞完成文件读取与解析；成功仅证明文件可解析，profiles 在后续建点时按三级提取链叠加。

# Notes
须在建点前调用。失败归因：Failed=路径空/文件不可读/文件为空/load_XML_profiles_file 失败（rc 整值回显便于对照官方错误码）。
"""
CREATE_NODE_DESC = """
# Overview
创建命名 DDS 节点（每节点一个独立 DDS 参与者）；应用已加载 XML 缓存与 UDP/TCP discovery server 直配（空串=不直配）在创建时叠加。

# Inputs
CreateNodeRequest：node_name（唯一节点名，非空）、domain_id（[0,232]，默认经环境变量回落）、udp_discover_server_locator/tcp_discover_server_locator（直配 locator，默认经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步创建参与者并登记内部资源；执行于服务请求池线程。

# Notes
节点名进程内唯一，重名拒绝。失败归因：Failed=节点名空/domain_id 越界/节点重名/setDomainId 失败（非法 serverLocator 项回显于 msg）。
"""
DELETE_NODE_DESC = """
# Overview
按名称删除已登记节点并释放资源（参与者与全部关联实体）；删除后节点名可复用。

# Inputs
String 包：value（待删除节点名）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步执行节点 teardown 释放与登记移除；执行于服务请求池线程。

# Notes
失败归因：Failed=节点不存在。
"""
CREATE_PUB_TOPIC_DESC = """
# Overview
在节点注册发布主题（类型注册 + topic 建/复用 + DataWriter 创建 + 登记表）。

# Inputs
CreatePubTopicRequest：node_name（目标节点名）、topic_name（主题名）、type（消息类型实例 XxxPubSubType()，caller 构造）、qos（DDSQosProfile，全哨兵默认保持 Fast DDS 底座，ROS2 底座用 DDSQosProfile.ros2_default_publisher()）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步注册；type 实例由服务端持有（Python 引用语义，成败与否 caller 不再依赖其生命周期）。同名同类型 topic 复用，同名异类型拒绝；qos 非哨兵项逐项覆盖底座。

# Notes
注册后即可发布（publish/loan 随后续端点段交付）。失败归因：Failed=节点不存在/注册失败（含未累积 type/主题重名/同名异类型/QoS 非法组合）。
"""
CREATE_SUB_TOPIC_DESC = """
# Overview
在节点注册订阅主题（携带逐条回调）。

# Inputs
CreateSubTopicRequest：node_name（目标节点名）、topic_name（主题名）、type（消息类型实例 XxxPubSubType()，caller 构造）、callback（每收到一条消息回调一次；消息实例仅回调期间有效）、qos（DDSQosProfile，全哨兵默认保持 Fast DDS 底座）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步注册；type 实例由服务端持有（Python 引用语义，成败与否 caller 不再依赖其生命周期）；callback 经订阅路径逐条投递（在绑定内部接收线程执行）。同名同类型 topic 复用，同名异类型拒绝；qos 非哨兵项逐项覆盖底座（无 lifespan 项，writer 侧策略订阅端忽略）。

# Notes
回调生命周期由节点管理，节点删除时随订阅一并清理。失败归因：Failed=节点不存在/注册失败（含未累积 type/未累积 callback/主题重名/QoS 非法组合）。
"""
PUBLISH_DESC = """
# Overview
经节点同步发布一条消息。

# Inputs
PublishRequest：node_name（目标节点名）、topic_name（已注册发布主题名）、data（消息实例，借用语义：同步写入，caller 保留并自行管理其生命周期）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步发布（经中间件序列化路径；零拷贝路径见 /loan）。主题须先经 create_pub_topic 注册。

# Notes
data 所有权不转移。失败归因：Failed=节点不存在/发布失败（含主题未注册/数据空）。
"""
LOAN_DESC = """
# Overview
从 writer 池借出发布缓冲（零拷贝免序列化；非 plain 类型或池耗尽即失败，回退普通发布路径）。

# Inputs
LoanRequest：node_name（目标节点名）、topic_name（已注册发布主题名）。

# Outputs
data 负载 LoanSample 包（sample 从池借出，caller 经 /publish 发布或 /return_loan 归还交回中间件）；失败 msg。

# Behavior
同步借出；借出样本在发布/归还前归 caller 填值。

# Notes
链式 API 侧 loan() 以返回样本判空作失败判定。绑定未暴露可用借出通道时借出恒失败，业务以判空分支回退普通发布路径。失败归因：Failed=节点不存在/借出失败（含主题未注册）。
"""
RETURN_LOAN_DESC = """
# Overview
归还未发布的借出缓冲（sample 交回中间件 writer 池）。

# Inputs
ReturnLoanRequest：node_name（目标节点名）、topic_name（已注册发布主题名）、sample（/loan 借出的样本）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步归还，无域内副作用。

# Notes
归还成功后样本指针即失效，不得再访问；已发布的 sample 不经此归还（发布即交回中间件）。绑定未暴露可用归还通道时归还恒失败（借出恒失败场景下亦无样本可归还）。失败归因：Failed=节点不存在/归还失败（含主题未注册/样本空）。
"""
