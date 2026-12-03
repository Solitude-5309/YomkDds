#pragma once
#include <string_view>

/**
 * @brief Service endpoint URL constants for the YomkDds extension
 *
 * Grouped per service: core communication (YomkDdsHandler), type-agnostic
 * debugging (YomkDdsDebugHandler), bag record/replay (YomkDdsBagHandler).
 * Endpoint behavior is documented by the YOMKDDS_* macros in YomkDdsAPI.h.
 *
 * @note This extension's constants are grouped under yomk::url::dds (the
 *       yomk::url root itself is open — other extensions append their own
 *       domains there). Request chains must reference these constants
 *       instead of raw URL literals.
 */
// @zh: YomkDds 扩展服务端点 URL 常量（归组于 yomk::url::dds 子命名空间——yomk::url
// @zh: 根本身开放，其他扩展在同风格下追加各自的域）；请求链一律引用常量，不裸写 URL 字面量
namespace yomk::url::dds
{
// --- YomkDdsHandler ---

/** @brief Extension-wide version query endpoint (shared by all three suites: one library, one version string) */
// @zh: 全扩展版本查询端点（三套件共用——同一库同一版本串，root yomk::dds().version() 指向此端点）
inline constexpr std::string_view kGetVersion = "/YomkDdsHandler/get_version";

/** @brief Fast DDS XML profiles load endpoint */
// @zh: 加载 Fast DDS XML profiles 端点
inline constexpr std::string_view kLoadCfg = "/YomkDdsHandler/load_cfg";

/** @brief Create a DDS node endpoint */
// @zh: 创建 DDS 节点端点
inline constexpr std::string_view kCreateNode = "/YomkDdsHandler/create_node";

/** @brief Delete a DDS node endpoint */
// @zh: 删除 DDS 节点端点
inline constexpr std::string_view kDeleteNode = "/YomkDdsHandler/delete_node";

/** @brief Register a publisher topic endpoint */
// @zh: 注册发布主题端点
inline constexpr std::string_view kCreatePubTopic = "/YomkDdsHandler/create_pub_topic";

/** @brief Register a subscriber topic endpoint */
// @zh: 注册订阅主题端点
inline constexpr std::string_view kCreateSubTopic = "/YomkDdsHandler/create_sub_topic";

/** @brief Publish one message endpoint */
// @zh: 发布消息端点
inline constexpr std::string_view kPublish = "/YomkDdsHandler/publish";

/** @brief Loan a publish buffer (zero-copy) endpoint */
// @zh: 借出发布缓冲（零拷贝）端点
inline constexpr std::string_view kLoan = "/YomkDdsHandler/loan";

/** @brief Discard an un-published loaned buffer endpoint */
// @zh: 归还未发布的借出缓冲端点
inline constexpr std::string_view kReturnLoan = "/YomkDdsHandler/return_loan";

// 语义描述常量：五章节 R"(...)" 块，与上方 URL 常量按序一一对应（installFunc 第四参引用；格式惯例见 skills/yomkserver-modular/reference.md「installFunc / weakFunc」）
inline constexpr const char* kGetVersionDesc = R"(
# Overview
返回扩展版本串（三套件共用——同一库同一版本串；root yomk::dds().version() 指向此端点）。

# Inputs
无包（无请求负载）。

# Outputs
data 负载 String 包（版本串）；成功 msg。

# Behavior
同步只读查询，返回编译期注入的版本宏，无副作用。

# Notes
只读端点，线程安全。
)";
inline constexpr const char* kLoadCfgDesc = R"(
# Overview
加载 Fast DDS XML profiles 文件并缓存 raw 串（节点层 QoS 提取链吃 raw 串而非文件路径）；再次成功调用整体替换缓存。

# Inputs
LoadCfgRequest：xmlPath（文件路径，相对/绝对均可，默认经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步阻塞完成文件读取与解析；成功仅证明文件可解析，profiles 在后续建点时按三级提取链叠加。

# Notes
须在建点前调用。失败归因：Failed=路径空/文件不可读/文件为空/load_XML_profiles_file 失败（rc 整值回显便于对照官方错误码）。
)";
inline constexpr const char* kCreateNodeDesc = R"(
# Overview
创建命名 DDS 节点（每节点一个独立 DDS 参与者）；应用已加载 XML 缓存与 UDP/TCP discovery server 直配（空串=不直配）在创建时叠加。

# Inputs
CreateNodeRequest：nodeName（唯一节点名，非空）、domainId（[0,232]，默认经环境变量回落）、udpDiscoverServerLocator/tcpDiscoverServerLocator（直配 locator，默认经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步创建参与者并登记内部资源；执行于服务请求池线程。

# Notes
节点名进程内唯一，重名拒绝。失败归因：Failed=节点名空/domainId 越界/节点重名/setDomainId 失败（非法 serverSpec 项回显于 msg）。
)";
inline constexpr const char* kDeleteNodeDesc = R"(
# Overview
按名称删除节点并释放资源。

# Inputs
String 包（待删除节点名）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步执行节点删除与内部资源释放。

# Notes
失败归因：Failed=节点不存在。
)";
inline constexpr const char* kCreatePubTopicDesc = R"(
# Overview
在节点注册发布主题。

# Inputs
CreatePubTopicRequest：nodeName、topicName、type（TopicDataType* 实例，caller new）、qos（全哨兵默认保持 Fast DDS 基座）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步注册；type 所有权无条件接管（caller new、服务全路径负责释放，成败皆然）。

# Notes
注册后即可经 /publish 发布或经 /loan 借出零拷贝缓冲。失败归因：Failed=节点不存在/注册失败。
)";
inline constexpr const char* kCreateSubTopicDesc = R"(
# Overview
在节点注册订阅主题（携带逐条回调）。

# Inputs
CreateSubTopicRequest：nodeName、topicName、type（TopicDataType* 实例，caller new）、callback（每收到一条消息回调一次）、qos（全哨兵默认保持 Fast DDS 基座）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步注册；type 所有权无条件接管（caller new、服务全路径负责释放，成败皆然）；callback 经订阅路径逐条投递。

# Notes
回调生命周期由节点管理，节点删除时随订阅一并清理。失败归因：Failed=节点不存在/注册失败。
)";
inline constexpr const char* kPublishDesc = R"(
# Overview
经节点同步发布一条消息。

# Inputs
PublishRequest：nodeName、topicName、data（借用非所有权消息实例指针，写入后归 caller 管理）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步发布（经中间件序列化路径；零拷贝路径见 /loan）。

# Notes
data 所有权不转移。失败归因：Failed=节点不存在/发布失败。
)";
inline constexpr const char* kLoanDesc = R"(
# Overview
从 writer 池借出发布缓冲（零拷贝免序列化；非 plain 类型或池耗尽即失败，回退普通发布路径）。

# Inputs
LoanRequest：nodeName、topicName。

# Outputs
data 负载 LoanSample 包（sample 从池借出，caller 经 /publish 发布或 /return_loan 归还交回中间件）；失败 msg。

# Behavior
同步借出；借出样本在发布/归还前归 caller 填值。

# Notes
链式 API 侧 loan() 以返回指针判空作失败判定。失败归因：Failed=节点不存在/借出失败。
)";
inline constexpr const char* kReturnLoanDesc = R"(
# Overview
归还未发布的借出缓冲（sample 交回中间件 writer 池）。

# Inputs
ReturnLoanRequest：nodeName、topicName、sample（/loan 借出的样本指针）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步归还，无域内副作用。

# Notes
已发布的 sample 不经此归还（发布即交回中间件）。失败归因：Failed=节点不存在/归还失败。
)";

// --- YomkDdsDebugHandler ---

/** @brief Create the debug node endpoint (single node per process) */
// @zh: 创建调试节点端点（单节点模型）
inline constexpr std::string_view kDebugCreateNode = "/YomkDdsDebugHandler/create_node";

/** @brief Quit debugging and delete the debug node endpoint */
// @zh: 退出调试（删除调试节点）端点
inline constexpr std::string_view kDebugDeleteNode = "/YomkDdsDebugHandler/delete_node";

/** @brief Register a topic-print observer endpoint */
// @zh: 登记调试主题（逐条投递回调）端点
inline constexpr std::string_view kDebugPrintTopic = "/YomkDdsDebugHandler/print_topic";

/** @brief List discovered topics in the domain endpoint */
// @zh: 列出域内主题端点
inline constexpr std::string_view kDebugListTopics = "/YomkDdsDebugHandler/list_topics";

/** @brief Query topic discovery details endpoint */
// @zh: 查询主题详情端点
inline constexpr std::string_view kDebugGetTopicInfo = "/YomkDdsDebugHandler/get_topic_info";

/** @brief Reverse-lookup topics by data type name endpoint */
// @zh: 按数据类型反查主题端点
inline constexpr std::string_view kDebugFindTopics = "/YomkDdsDebugHandler/find_topics";

/** @brief Dump IDL struct of a data type endpoint */
// @zh: 按类型名输出 IDL 结构端点
inline constexpr std::string_view kDebugShowInterface = "/YomkDdsDebugHandler/show_interface";

/** @brief List all discovered data type names endpoint */
// @zh: 列出全部类型名端点
inline constexpr std::string_view kDebugListInterfaces = "/YomkDdsDebugHandler/list_interfaces";

/** @brief Query a publishable example for a topic endpoint */
// @zh: 查询主题发布示例端点
inline constexpr std::string_view kDebugGetTopicExample = "/YomkDdsDebugHandler/get_topic_example";

/** @brief Query the message description (type name + JSON template) endpoint */
// @zh: 查询消息描述两要素端点
inline constexpr std::string_view kDebugGetTopicMsg = "/YomkDdsDebugHandler/get_topic_msg";

/** @brief Publish a JSON payload to a topic endpoint */
// @zh: 发布 JSON 载荷消息端点
inline constexpr std::string_view kDebugStartPub = "/YomkDdsDebugHandler/start_pub";

/** @brief Stop a repeating topic_pub session endpoint (protocol bridge to the ctrl flag) */
// @zh: 停止持续发布会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kDebugStopPub = "/YomkDdsDebugHandler/stop_pub";

/** @brief List named participants in the domain endpoint */
// @zh: 列出域内节点端点
inline constexpr std::string_view kDebugListNodes = "/YomkDdsDebugHandler/list_nodes";

/** @brief Query pub/sub topic lists of a named participant endpoint */
// @zh: 查询节点发布/订阅清单端点
inline constexpr std::string_view kDebugGetNodeInfo = "/YomkDdsDebugHandler/get_node_info";

// 语义描述常量：五章节 R"(...)" 块，与上方 URL 常量按序一一对应（installFunc 第四参引用）
inline constexpr const char* kDebugCreateNodeDesc = R"(
# Overview
创建调试节点（单节点模型，进程内仅一个）；应用已加载 XML 缓存与 UDP/TCP discovery server 直配（空串=不直配）在创建时叠加。

# Inputs
DebugCreateNodeRequest：domainId（[0,232]，默认经环境变量回落）、udpDiscoverServerLocator/tcpDiscoverServerLocator（直配 locator，默认经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步创建参与者；执行于服务请求池线程。

# Notes
节点已存在即拒绝。失败归因：Failed=domainId 越界/节点已存在/setDomainId 失败。
)";
inline constexpr const char* kDebugDeleteNodeDesc = R"(
# Overview
删除调试节点并按节点层顺序清理（停工作线程 → reader → topic → subscriber → participant）。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步执行节点层顺序清理。

# Notes
失败归因：Failed=节点未建。
)";
inline constexpr const char* kDebugPrintTopicDesc = R"(
# Overview
登记主题观察（逐条投递收到的消息）。

# Inputs
DebugPrintTopicRequest：topicName（观察主题）、output（逐条投递回调，经 setOutputSink 原样转交节点）、qos（动态订阅 reader QoS）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步登记；回调经订阅路径逐条投递。

# Notes
output 须先于订阅就位。失败归因：Failed=回调空/节点未建/订阅失败（拒绝原因由节点层归类透传）。
)";
inline constexpr const char* kDebugListTopicsDesc = R"(
# Overview
列出域内已发现主题（topicName+typeName）。

# Inputs
DebugListTopicsRequest：stableRounds（连续不变快照轮数）、intervalMs（快照轮询间隔毫秒）。

# Outputs
data 负载 TopicInfoList 包；成功 msg。

# Behavior
同步执行；收敛等待约 stableRounds*intervalMs 后返回快照。

# Notes
失败归因：空列表不按失败（合法状态）。
)";
inline constexpr const char* kDebugGetTopicInfoDesc = R"(
# Overview
查询单主题详情（含端点详情，展示与否由调用方决定）。

# Inputs
DebugGetTopicInfoRequest：topicName（精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 TopicInfo 包；成功 msg。

# Behavior
同步查询，收敛参数独立于其他端点。

# Notes
失败归因：Failed=节点未建/主题未发现。
)";
inline constexpr const char* kDebugFindTopicsDesc = R"(
# Overview
按数据类型名反查主题名清单（find 族语义：无匹配按失败，便于暴露类型名拼写错误）。

# Inputs
DebugFindTopicsRequest：typeName（精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 StringArray 包（主题名清单）；成功 msg。

# Behavior
同步查询，收敛参数独立。

# Notes
失败归因：Failed=节点未建/类型无匹配主题。
)";
inline constexpr const char* kDebugShowInterfaceDesc = R"(
# Overview
按类型名经 TypeObject 反射采集 IDL 结构（find 族语义：类型未出现按失败）。

# Inputs
DebugShowInterfaceRequest：typeName（精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 InterfaceInfo 包；成功 msg。

# Behavior
同步反射采集。

# Notes
失败归因：Failed=节点未建/类型未发现/TypeObject 不可得/顶层非 struct/反射采集失败（原因由节点层归类透传）。
)";
inline constexpr const char* kDebugListInterfacesDesc = R"(
# Overview
列出域内全部已发现数据类型名（字典序去重；find 族语义：空结果按失败，便于暴露域号或收敛参数配置错误）。

# Inputs
DebugListInterfacesRequest：stableRounds、intervalMs。

# Outputs
data 负载 StringArray 包（类型名清单）；成功 msg。

# Behavior
同步查询，收敛参数独立。

# Notes
失败归因：Failed=节点未建/域内无任何类型。
)";
inline constexpr const char* kDebugGetTopicExampleDesc = R"(
# Overview
查询主题发布示例（info 族语义：主题未发现按失败）。

# Inputs
DebugGetTopicExampleRequest：topicName（精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 TopicExampleInfo 包（段头/IDL 语法/发布命令由调用方渲染）；成功 msg。

# Behavior
同步生成示例。

# Notes
失败归因：Failed=节点未建/主题未发现/类型侧/示例生成失败（原因由节点层按步归类透传）。
)";
inline constexpr const char* kDebugGetTopicMsgDesc = R"(
# Overview
查询消息描述两要素（类型名+JSON 模板；info 族语义：主题未发现按失败）。

# Inputs
DebugGetTopicMsgRequest：topicName（精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 TopicMessageInfo 包；成功 msg。

# Behavior
同步生成模板。

# Notes
失败归因：Failed=节点未建/主题未发现/JSON 模板生成失败（原因由节点层按步归类透传）。
)";
inline constexpr const char* kDebugStartPubDesc = R"(
# Overview
向主题发布 JSON 载荷消息；repeatIntervalMs>0 为持续发布模式，周期发送至停止标志置位（/stop_pub 或 Ctrl+C）或发满 maxTimes 条。

# Inputs
DebugTopicPubRequest：topicName（目标主题，须已发现）、json（载荷，同 get_topic_msg 模板形状）、stableRounds/intervalMs（期望建匹配收敛参数）、repeatIntervalMs（0=单次发布）、requiredSubscribers（期望建匹配订阅端数，0=自动收敛）、maxTimes（发布计数上限含首轮）、qos（临时 writer QoS）。

# Outputs
data 负载 TopicPublishInfo 包（发布计数含首轮，单次发布同样非空）；成功 msg。

# Behavior
持锁长驻阻塞（repeat 模式期间本服务其他带锁端点串行化）；向域内真实发布数据，非幂等。

# Notes
前置条件：调试节点已创建；主题类型已出现在域内。失败归因：Failed=节点未建/发布失败（原因由节点层归类透传；期望建匹配等待期被置位中断同样报错返回）。
)";
inline constexpr const char* kDebugStopPubDesc = R"(
# Overview
停止持续发布会话：协议桥接置位进程内控制面标志 g_debugPubStop。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "stop requested"。

# Behavior
无锁直置（绝不取 mtx_——start_pub 持锁长驻阻塞期间本端点必须可调度）；被阻塞的 start_pub 随之收尾带回发布计数。

# Notes
幂等，重复置位无害。
)";
inline constexpr const char* kDebugListNodesDesc = R"(
# Overview
列出域内命名参与者。

# Inputs
DebugListNodesRequest：stableRounds、intervalMs。

# Outputs
data 负载 StringArray 包（参与者名清单）；成功 msg。

# Behavior
同步查询，收敛参数独立。

# Notes
空列表合法（域内暂无命名参与者），不按失败。
)";
inline constexpr const char* kDebugGetNodeInfoDesc = R"(
# Overview
查询命名参与者的发布/订阅主题清单。

# Inputs
DebugGetNodeInfoRequest：nodeName（participant_name 精确匹配）、stableRounds、intervalMs。

# Outputs
data 负载 NodeInfo 包；成功 msg。

# Behavior
同步查询，收敛参数独立。

# Notes
失败归因：Failed=节点未建/参与者未发现。
)";

// --- YomkDdsBagHandler ---

/** @brief Create the bag node endpoint (single node per process) */
// @zh: 创建 bag 节点端点（单节点模型）
inline constexpr std::string_view kBagCreateNode = "/YomkDdsBagHandler/create_node";

/** @brief Quit recording and delete the bag node endpoint */
// @zh: 退出录制（删除 bag 节点）端点
inline constexpr std::string_view kBagDeleteNode = "/YomkDdsBagHandler/delete_node";

/** @brief Record topics to an mcap bag endpoint (blocking) */
// @zh: 录制主题端点（阻塞）
inline constexpr std::string_view kBagStartRecord = "/YomkDdsBagHandler/start_record";

/** @brief Show bag metadata endpoint */
// @zh: 查看 bag 元信息端点
inline constexpr std::string_view kBagGetInfo = "/YomkDdsBagHandler/get_info";

/** @brief Rebuild bag metadata endpoint */
// @zh: 重建 bag 元信息端点
inline constexpr std::string_view kBagReindex = "/YomkDdsBagHandler/reindex";

/** @brief Convert/merge bags endpoint */
// @zh: 转换 bag 端点
inline constexpr std::string_view kBagConvert = "/YomkDdsBagHandler/convert";

/** @brief Replay an mcap bag endpoint (blocking) */
// @zh: 回放 bag 端点（阻塞）
inline constexpr std::string_view kBagStartPlay = "/YomkDdsBagHandler/start_play";

/** @brief Stop a recording session endpoint (protocol bridge to the ctrl flag) */
// @zh: 停止录制会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagStopRecord = "/YomkDdsBagHandler/stop_record";

/** @brief Pause a recording session endpoint (protocol bridge to the ctrl flag) */
// @zh: 暂停录制会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagPauseRecord = "/YomkDdsBagHandler/pause_record";

/** @brief Resume a paused recording session endpoint (protocol bridge to the ctrl flag) */
// @zh: 恢复暂停的录制会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagResumeRecord = "/YomkDdsBagHandler/resume_record";

/** @brief Stop a playing session endpoint (protocol bridge to the ctrl flag) */
// @zh: 停止回放会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagStopPlay = "/YomkDdsBagHandler/stop_play";

/** @brief Pause a playing session endpoint (protocol bridge to the ctrl flag) */
// @zh: 暂停回放会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagPausePlay = "/YomkDdsBagHandler/pause_play";

/** @brief Resume a paused playing session endpoint (protocol bridge to the ctrl flag) */
// @zh: 恢复暂停的回放会话端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagResumePlay = "/YomkDdsBagHandler/resume_play";

/** @brief Set the playback rate endpoint (protocol bridge to the ctrl flag) */
// @zh: 设置回放速率端点（协议桥接到进程内控制面标志）
inline constexpr std::string_view kBagSetPlayRate = "/YomkDdsBagHandler/set_play_rate";

// 语义描述常量：五章节 R"(...)" 块，与上方 URL 常量按序一一对应（installFunc 第四参引用）
inline constexpr const char* kBagCreateNodeDesc = R"(
# Overview
创建 bag 节点（单节点模型，进程内仅一个）；应用已加载 XML 缓存与 UDP/TCP discovery server 直配（空串=不直配）在创建时叠加。

# Inputs
BagCreateNodeRequest：domainId（[0,232]，默认经环境变量回落）、udpDiscoverServerLocator/tcpDiscoverServerLocator（直配 locator，默认经环境变量回落）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步创建参与者；执行于服务请求池线程。

# Notes
节点已存在即拒绝。失败归因：Failed=domainId 越界/节点已存在/setDomainId 失败。
)";
inline constexpr const char* kBagDeleteNodeDesc = R"(
# Overview
删除 bag 节点并按节点层顺序清理（reader → data → topic → subscriber → participant）。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步执行节点层顺序清理。

# Notes
失败归因：Failed=节点未建。
)";
inline constexpr const char* kBagStartRecordDesc = R"(
# Overview
录制主题至 mcap bag（长驻阻塞至 g_bagRecordStop 置位——/stop_record 或 SIGINT——触发节点层收尾返回；/pause_record 冻结订阅写路径）。

# Inputs
BagStartRecordRequest：topics（至少 1 个，支持 "*" 通配项）、outputDir（空=时间戳默认 bag_<...>）、maxBagSize（单文件分片字节阈值，0=不分片）、maxBagDurationSec（单文件分片秒阈值，0=不分片）、maxCacheSize（写缓存双缓冲字节，0=直写）。

# Outputs
data 负载 RecordResult 包（bag 目录+逐主题统计，通配项已展开，保持录制清单顺序）；成功 msg。

# Behavior
持锁长驻阻塞（录制期间本服务其他带锁端点串行化）；向输出目录写 bag 文件，非幂等（每次调用产生新录制会话）。

# Notes
前置条件：bag 节点已创建；topics 非空且无空主题名。失败归因：Failed=topics 空/含空主题名/节点未建/启动校验失败（无端点主题，节点层逐主题列于 msg）。
)";
inline constexpr const char* kBagGetInfoDesc = R"(
# Overview
读取 bag 元信息（metadata.json 字段+目录递归总字节）。

# Inputs
BagInfoRequest：bagDir（须含 metadata.json）。

# Outputs
data 负载 BagInfo 包（行标签/单位/人类可读时间由调用方渲染）；成功 msg。

# Behavior
同步纯文件操作，不依赖节点不取锁。

# Notes
失败归因：Failed=bagDir 空/读取失败。
)";
inline constexpr const char* kBagReindexDesc = R"(
# Overview
重建 bag 元信息（重建 metadata.json）。

# Inputs
BagReindexRequest：bagDir（metadata.json 可缺失/损坏）。

# Outputs
data 无负载；成功 msg。

# Behavior
同步纯文件操作，不依赖节点不取锁。

# Notes
适用于 metadata.json 丢失/损坏的 bag 修复。失败归因：Failed=bagDir 空/重建失败。
)";
inline constexpr const char* kBagConvertDesc = R"(
# Overview
按 output_bags 配置转换/合并 bag。

# Inputs
BagConvertRequest：inputs（至少 1 个，拒绝重复）、cfgPath（JSON 配置路径，顶层 output_bags 数组）。

# Outputs
data 负载 ConvertResult 包（逐输出 bag 统计，保持配置序）；成功 msg。

# Behavior
同步纯文件操作，不依赖节点不取锁。

# Notes
失败归因：Failed=inputs 空/cfgPath 空/转换失败。
)";
inline constexpr const char* kBagStartPlayDesc = R"(
# Overview
回放 mcap bag（长驻阻塞至 EOS 或 g_bagPlayStop 置位——/stop_play 或 SIGINT——触发节点层收尾返回；/pause_play 冻结时间轴）。

# Inputs
BagStartPlayRequest：bagDir（须含 metadata.json）、playbackRate（>0，2.0 两倍速）、topics（空=全部，支持一个 '*' 通配）、loop（播完从头循环）、startOffset（从 bag 开头跳过秒数）、delay（每轮起始延迟秒）、waitForAllAckedMs（-1 不等/0 永久/>0 逐主题超时）、topicRemaps（"old:=new" 原始串）、readAheadQueueSize（预读队列深度）、qosOverridesPath（JSON：bag 主题→reliability/durability）。

# Outputs
data 负载 PlayResult 包（bag 目录+逐主题统计，bag 预扫序，topicName 为发布名）；成功 msg。

# Behavior
持锁长驻阻塞（回放期间本服务其他带锁端点串行化）；向域内真实发布 bag 数据，非幂等。

# Notes
前置条件：bag 节点已创建；bagDir 非空；playbackRate>0；startOffset/delay 非负。失败归因：Failed=bagDir 空/playbackRate<=0/startOffset<0/delay<0/节点未建/预扫失败（目录不存在/旧 bag 拒播/qos 非法/topics 未命中 bag 清单，节点层列于 msg）。
)";
inline constexpr const char* kBagStopRecordDesc = R"(
# Overview
停止录制会话：协议桥接置位进程内控制面标志 g_bagRecordStop。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "stop requested"。

# Behavior
无锁直置（绝不取 mtx_——/start_record 持锁长驻阻塞期间本端点必须可调度）；录制循环轮询到置位即收尾返回并带回逐主题统计。

# Notes
幂等，重复置位无害。
)";
inline constexpr const char* kBagPauseRecordDesc = R"(
# Overview
暂停录制会话：置位 g_bagRecordPaused 冻结订阅写路径。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "pause requested"。

# Behavior
无锁直置（同 stop_record）；恢复由 /resume_record 控制。

# Notes
幂等。
)";
inline constexpr const char* kBagResumeRecordDesc = R"(
# Overview
恢复录制会话：复位 g_bagRecordPaused，订阅写路径继续落盘。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "resume requested"。

# Behavior
无锁直置（同 stop_record）。

# Notes
幂等。
)";
inline constexpr const char* kBagStopPlayDesc = R"(
# Overview
停止回放会话：协议桥接置位进程内控制面标志 g_bagPlayStop。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "stop requested"。

# Behavior
无锁直置（绝不取 mtx_——/start_play 持锁长驻阻塞期间本端点必须可调度）；回放线程在各阻塞处轮询到置位即收尾返回并带回逐主题统计。

# Notes
幂等，重复置位无害。
)";
inline constexpr const char* kBagPausePlayDesc = R"(
# Overview
暂停回放会话：置位 g_bagPlayPaused 冻结时间轴。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "pause requested"。

# Behavior
无锁直置（同 stop_play）；读线程被队列满反压自然停住。

# Notes
幂等。
)";
inline constexpr const char* kBagResumePlayDesc = R"(
# Overview
恢复回放会话：复位 g_bagPlayPaused 并重锚时间基准（对齐 ros2 PlayerClock 语义）。

# Inputs
无包（无请求负载）。

# Outputs
data 无负载；成功 msg "resume requested"。

# Behavior
无锁直置（同 stop_play）。

# Notes
幂等。
)";
inline constexpr const char* kBagSetPlayRateDesc = R"(
# Overview
设置回放速率倍率（2.0 两倍速、0.5 半倍速）：经 bagPlaySetRate 生效。

# Inputs
BagPlayRateRequest：rate（倍率）。

# Outputs
data 无负载；成功 msg "rate set"。

# Behavior
无锁直置（同 stop_play）；rate<=0 由节点层校验拒绝并保持原值。

# Notes
失败归因：Failed=rate<=0。
)";
}  // namespace yomk::url::dds
