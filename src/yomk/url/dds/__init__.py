# /YomkDdsHandler/* YomkDds 核心通信 URL 常量（参照 C++ main 分支 YomkDdsHandler
# 服务命名；与框架 src/yomk/url/<域>/ 同构）。yomk.url 为纯命名空间层（与 yomk.msgs
# 同构，无 __init__）：扩展自带 yomk/url/dds/ 叶子子包即可并入框架常量池，与
# yomk/url/ctx 等平级共存。
#
# 常量命名参照 C++ 套件总则：归组于 yomk.url.dds 子命名空间，不带 dds 前缀。
#
# 使用方式（推荐优先）：dds 域 builder（dds().version() 等）为模块自有便捷入口，
# 统一请求形态（server 域链式，屏蔽 URL 之下的路由细节）：
#   server().url(GET_VERSION).msg(None).request()
#
# 端点登记进度（参照 C++ main 的 9 端点清单，每步一个接口）：
#   [x] GET_VERSION —— 版本查询：纯查询不碰 DDS，忽略载荷；data 位为 "YomkDds v<版本>" 字符串
#   [x] CREATE_NODE —— 创建节点：CreateNodeRequest；data 位无负载，成功 msg
#   [ ] LOAD_CFG / DELETE_NODE / CREATE_PUB_TOPIC / CREATE_SUB_TOPIC
#       / PUBLISH / LOAN / RETURN_LOAN —— 常量随各接口计划段逐步登记
__all__ = [
    "GET_VERSION",
    "CREATE_NODE",
    "CREATE_NODE_DESC",
]

GET_VERSION = "/YomkDdsHandler/get_version"
CREATE_NODE = "/YomkDdsHandler/create_node"

# 语义描述常量：五章节块，与上方 URL 常量一一对应（install_func 第四参引用；
# 格式惯例见 skills/yomkserverpy-modular/reference.md「install_func / weakFunc」；
# 文案移植 C++ main kCreateNodeDesc，Inputs 字段名按 Python 载荷 snake_case，
# Notes 段 setDomainId 失败对应端点实际回显的错误串文本 "setDomainId error"）。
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
