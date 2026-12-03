#pragma once
#include <string>
#include <utility>
#include <vector>

#include <yomk/server/YomkServerApi.h>
#include "YomkDdsBagHandler.h"   // flat quoted includes: install tree, test tree and main tree all resolve same-dir
#include "YomkDdsDebugHandler.h"
#include "YomkDdsMsg.h"
#include "YomkDdsHandler.h"
#include "YomkDdsUrl.h"

// Maintainer notes: this header exposes the chained Api only (the macro form is
// fully retired). The core communication suite, the debug suite and the bag suite
// are all chained (yomk::dds(), yomk::dds().debug(), yomk::dds().bag()). Each
// terminator wraps one unified request:
// yomk::server().url(<yomk::url constant>).msg(<yomk::msgs message>).request().
// URLs come from YomkDdsUrl.h, payload structures from YomkDdsPayload.h,
// message declarations from YomkDdsMsg.h.

// ===== YomkDdsHandler — core communication =====
// Node lifecycle as yomk::dds().node(name)[.domain/.udp_ds/.tcp_ds()].create() /
// .remove(); topic registration as yomk::dds().node(name).topic(name)[.type()
// (required)][.qos()].create_pub() or [.sub_cb()].create_sub(); publishing via
// [.data()].publish(), zero-copy through loan()/[.sample()].return_loan(); XML profiles
// via [.xml(path)].load_cfg(); version via version(). Every terminator returns
// yomk::payload::Response except loan(), whose pointer emptiness is the failure test.
// Full behavior: docs/features/core-communication.md
// 设计对齐 YomkServer 链式 API（srv_info/log）：域入口按值返回 builder，builder 机制
// 内敛于 yomk::detail::dds，调用方全程以 auto 接收，从不具名引用类型；builder 禁止缓存复用。
// @zh: 节点生命周期 yomk::dds().node(name)[.domain/.udp_ds/.tcp_ds()].create() / .remove()；
// @zh: 主题登记 yomk::dds().node(name).topic(name)[.type()（必填）][.qos()].create_pub() 或
// @zh: [.sub_cb()].create_sub()；发布 [.data()].publish()；零拷贝 loan()/[.sample()].return_loan()；
// @zh: XML profiles [.xml(path)].load_cfg()；版本 version()；
// @zh: 终结均返回 yomk::payload::Response（仅 loan() 例外，以返回指针判空作失败判定）；
// @zh: 详见 docs/features/core-communication.md
namespace yomk::detail::dds
{
/**
 * @brief XML profiles loading facet: carries the explicit path accumulated by dds().xml(), terminated by load_cfg()
 */
// @zh: XML profiles 加载分面：承载 dds().xml() 累积的显式路径，load_cfg() 终结
class XmlBuilder
{
    std::string m_xmlPath;
public:
    explicit XmlBuilder(std::string xmlPath)
        : m_xmlPath(std::move(xmlPath))
    {
    }
    /**
     * @brief Load the Fast DDS XML profiles file given by xml() (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg;
     *         returns Invalid if YomkServer is not initialized
     * @note Must be called before node creation; a later successful call replaces
     *       the cache wholesale. Success only proves the file parses — profiles
     *       apply via the three-level extraction chain when nodes are created
     */
    // @zh: 加载 xml() 指定的 Fast DDS XML profiles 文件（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg；未初始化返回 Invalid
    // @zh: note 须在建点前调用；再次成功调用整体替换缓存；成功仅证明文件可解析，
    // @zh: profiles 在后续建点时按三级提取链叠加
    yomk::payload::Response load_cfg()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kLoadCfg)
            .msg(yomk::msgs::dds::LoadCfgRequest::shared(yomk::payload::dds::LoadCfgRequest{std::move(m_xmlPath)}))
            .request();
    }
};

/**
 * @brief Topic registration facet: carries the nodeName/topicName accumulated by
 *        node().topic(), required type() and optional qos() accumulators,
 *        terminated by create_pub() (publisher) or sub_cb()...create_sub() (subscriber);
 *        data()...publish() publishes one message on an already-registered publisher topic
 */
// @zh: 主题注册分面：承载 node().topic() 累积的节点名/主题名，type() 必填与
// @zh: qos() 可选累积器，create_pub()（发布）或 sub_cb()...create_sub()（订阅）终结；
// @zh: data()...publish() 向已注册发布主题发送一条消息
class TopicBuilder
{
    std::string m_nodeName;
    std::string m_topicName;
    void* m_type = nullptr;
    yomk::payload::dds::DDSQosProfile m_qos;
    yomk::payload::dds::DDSCallbackFunc m_callback;
    void* m_data = nullptr;
    void* m_sample = nullptr;
public:
    TopicBuilder(std::string nodeName, std::string topicName)
        : m_nodeName(std::move(nodeName)), m_topicName(std::move(topicName))
    {
    }
    /**
     * @brief Accumulate the message type instance
     * @param[in] type Message type instance (new XxxPubSubType())
     * @return Reference to self for chaining
     * @warning Ownership of type is transferred to the service; do not hold or
     *          free it afterwards regardless of the result
     */
    // @zh: 累积消息类型实例
    // @zh: type 消息类型实例（new XxxPubSubType()）
    // @zh: return 自身链式引用
    // @zh: warning type 所有权移交服务端，无论成败调用后 caller 不再持有/释放
    TopicBuilder& type(void* type)
    {
        m_type = type;
        return *this;
    }
    /**
     * @brief Accumulate the endpoint QoS description
     * @param[in] qos Endpoint QoS description DDSQosProfile; all-sentinel default
     *            keeps the Fast DDS base, DDSQosProfile::ros2DefaultPublisher() for ROS2
     * @return Reference to self for chaining
     */
    // @zh: 累积端点 QoS 描述
    // @zh: qos 端点 QoS 描述 DDSQosProfile；全哨兵=Fast DDS 默认底座，ROS2 用
    // @zh: DDSQosProfile::ros2DefaultPublisher()
    // @zh: return 自身链式引用
    TopicBuilder& qos(yomk::payload::dds::DDSQosProfile qos)
    {
        m_qos = std::move(qos);
        return *this;
    }
    /**
     * @brief Register a publisher topic on the node (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg
     */
    // @zh: 在节点上注册发布主题（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg
    yomk::payload::Response create_pub()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kCreatePubTopic)
            .msg(yomk::msgs::dds::CreatePubTopicRequest::shared(
                yomk::payload::dds::CreatePubTopicRequest{std::move(m_nodeName), std::move(m_topicName), m_type, std::move(m_qos)}))
            .request();
    }
    /**
     * @brief Accumulate the subscriber callback
     * @param[in] callback Invoked once per received message; the sample pointer
     *            is only valid during the callback
     * @return Reference to self for chaining
     */
    // @zh: 累积订阅回调
    // @zh: callback 每收到一条消息调用一次；消息实例指针仅回调期间有效
    // @zh: return 自身链式引用
    TopicBuilder& sub_cb(yomk::payload::dds::DDSCallbackFunc callback)
    {
        m_callback = std::move(callback);
        return *this;
    }
    /**
     * @brief Register a subscriber topic on the node (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg
     * @note sub_cb() is required — registering without a callback fails
     */
    // @zh: 在节点上注册订阅主题（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg
    // @zh: note sub_cb() 必填——未累积回调的注册返回错误
    yomk::payload::Response create_sub()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        if (!m_callback)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "sub_cb() callback is required");
        }
        return yomk::server().url(yomk::url::dds::kCreateSubTopic)
            .msg(yomk::msgs::dds::CreateSubTopicRequest::shared(
                yomk::payload::dds::CreateSubTopicRequest{std::move(m_nodeName), std::move(m_topicName), m_type, std::move(m_callback), std::move(m_qos)}))
            .request();
    }
    /**
     * @brief Accumulate the message instance pointer to publish
     * @param[in] data Borrowed (non-owning) message instance pointer
     * @return Reference to self for chaining
     */
    // @zh: 累积待发送的消息实例指针
    // @zh: data 借用（非所有权）消息实例指针
    // @zh: return 自身链式引用
    TopicBuilder& data(void* data)
    {
        m_data = data;
        return *this;
    }
    /**
     * @brief Publish one message on the already-registered publisher topic (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg
     * @note The publish writes synchronously; the topic must have been registered
     *       via create_pub() first
     */
    // @zh: 向已注册发布主题发送一条消息（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg
    // @zh: note publish 同步写入；主题须先经 create_pub() 注册，未注册返回错误
    yomk::payload::Response publish()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kPublish)
            .msg(yomk::msgs::dds::PublishRequest::shared(
                yomk::payload::dds::PublishRequest{std::move(m_nodeName), std::move(m_topicName), m_data}))
            .request();
    }
    /**
     * @brief Loan a publish buffer for zero-copy write, plain types only (request terminator)
     * @return Writer-pool sample pointer; nullptr on failure (non-loanable type or
     *         pool exhausted) or when YomkServer is not initialized
     * @note The only terminator that does not return Response — emptiness check
     *       on the return value is the failure test
     * @warning The pointer is reclaimed after each write; loan again per send
     */
    // @zh: 借出发布缓冲（仅 plain 类型，免序列化，请求终结）
    // @zh: return writer 池内待发样本指针；失败（非 loan 类型/池耗尽）或未初始化返回 nullptr
    // @zh: note 唯一非 Response 终结——返回值判空即失败判定
    // @zh: warning 每次 write 后指针即被中间件收回，须重新借出
    void* loan()
    {
        if (!requireServer())
        {
            return nullptr;
        }
        auto resp = yomk::server().url(yomk::url::dds::kLoan)
            .msg(yomk::msgs::dds::LoanRequest::shared(
                yomk::payload::dds::LoanRequest{std::move(m_nodeName), std::move(m_topicName)}))
            .request();
        if (resp.status != yomk::payload::ResStatus::Succeeded || !resp.data)
        {
            return nullptr;
        }
        auto loan = yomk::msgs::unpack<yomk::msgs::dds::LoanSample>(resp.data);
        return loan ? loan->msg.sample : nullptr;
    }
    /**
     * @brief Accumulate the loaned sample pointer to return
     * @param[in] sample Pointer obtained from the chained loan()
     * @return Reference to self for chaining
     */
    // @zh: 累积待归还的借出样本指针
    // @zh: sample 须为链式 loan() 借出的指针
    // @zh: return 自身链式引用
    TopicBuilder& sample(void* sample)
    {
        m_sample = sample;
        return *this;
    }
    /**
     * @brief Return an unpublished loaned sample to avoid writer-pool leak (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg
     * @note The pointer becomes invalid once returned; do not access it afterwards
     */
    // @zh: 归还未发布的借出样本，避免 writer 池泄漏（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg
    // @zh: note 归还成功后指针即失效，不得再访问
    yomk::payload::Response return_loan()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kReturnLoan)
            .msg(yomk::msgs::dds::ReturnLoanRequest::shared(
                yomk::payload::dds::ReturnLoanRequest{std::move(m_nodeName), std::move(m_topicName), m_sample}))
            .request();
    }
};

/**
 * @brief Node creation facet: carries the nodeName accumulated by dds().node(),
 *        optional domain()/udp_ds()/tcp_ds() accumulators (order-free), terminated by create()
 */
// @zh: 节点创建分面：承载 dds().node() 累积的节点名，domain()/udp_ds()/tcp_ds()
// @zh: 可选累积器（次序不限），create() 终结
class NodeBuilder
{
    std::string m_nodeName;
    uint32_t m_domainId = yomk::payload::dds::YomkDdsDefaultDomainId();                               // 缺省读 YOMKDDS_DDS_DOMAIN_ID
    std::string m_udpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultUdpDiscoverServers();  // 缺省经总开关读 YOMKDDS_UDP_DISCOVER_SERVERS
    std::string m_tcpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultTcpDiscoverServers();  // 缺省经总开关读 YOMKDDS_TCP_DISCOVER_SERVERS
public:
    explicit NodeBuilder(std::string nodeName)
        : m_nodeName(std::move(nodeName))
    {
    }
    /**
     * @brief Accumulate the DDS domain id
     * @param[in] domainId DDS domain id [0,232]
     * @return Reference to self for chaining
     */
    // @zh: 累积 DDS 域号
    // @zh: domainId DDS 域号 [0,232]
    // @zh: return 自身链式引用
    NodeBuilder& domain(uint32_t domainId)
    {
        m_domainId = domainId;
        return *this;
    }
    /**
     * @brief Accumulate the UDP channel discovery-server locator aggregate
     * @param[in] locator "ip[:port]" aggregate, semicolon-separated for multiple servers
     * @return Reference to self for chaining
     */
    // @zh: 累积 UDP 通道发现服务器直配聚合串
    // @zh: locator "ip[:port]" 聚合串，多 server 分号分隔
    // @zh: return 自身链式引用
    NodeBuilder& udp_ds(std::string locator)
    {
        m_udpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Accumulate the TCP channel discovery-server locator aggregate
     * @param[in] locator Same form as udp_ds()
     * @return Reference to self for chaining
     */
    // @zh: 累积 TCP 通道发现服务器直配聚合串
    // @zh: locator 形式同 udp_ds()
    // @zh: return 自身链式引用
    NodeBuilder& tcp_ds(std::string locator)
    {
        m_tcpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Switch into the topic registration facet with the topic name
     * @param[in] topicName Topic name to register on this node
     * @return Topic registration facet, terminated by create_pub() or create_sub()
     */
    // @zh: 切入主题注册分面并累积主题名
    // @zh: topicName 本节点待注册的主题名
    // @zh: return 主题注册分面，经 create_pub() 或 create_sub() 终结
    TopicBuilder topic(std::string topicName)
    {
        return TopicBuilder(m_nodeName, std::move(topicName));  // 拷贝节点名：node 分面其后仍可 create()
    }

    /**
     * @brief Create the DDS node, one dedicated DDS participant per node (request terminator)
     * @return Response; invalid locator input fails with the reason echoed back
     * @note nodeName is unique and must not be empty; only same-domain nodes
     *       interoperate. Unset accumulators keep the environment-variable defaults
     */
    // @zh: 创建 DDS 节点（每节点一个独立 DDS 参与者，请求终结）
    // @zh: return Response；非法直配串创建失败并回显原因
    // @zh: note nodeName 唯一且不可为空；仅同域节点可互通；未累积项保持环境变量缺省
    yomk::payload::Response create()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kCreateNode)
            .msg(yomk::msgs::dds::CreateNodeRequest::shared(
                yomk::payload::dds::CreateNodeRequest{std::move(m_nodeName), m_domainId, std::move(m_udpDiscoverServerLocator), std::move(m_tcpDiscoverServerLocator)}))
            .request();
    }
    /**
     * @brief Delete the node and destroy all its DDS entities (request terminator)
     * @return Response; fails when the node name is unknown
     * @note Destroy counterpart of create() on the same facet
     */
    // @zh: 删除节点并销毁其全部 DDS 实体（请求终结）
    // @zh: return Response；nodeName 不存在时返回错误
    // @zh: note 与 create() 同分面的销毁对
    yomk::payload::Response remove()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDeleteNode)
            .msg(yomk::msgs::String::shared(std::move(m_nodeName)))
            .request();
    }
};

// ===== YomkDdsDebugHandler — type-agnostic debugging =====
// Every terminator returns yomk::payload::Response and requires a debug node created
// first via yomk::dds().debug()[.domain/.udp_ds/.tcp_ds()].create(), deleted via
// yomk::dds().debug().quit(); a repeating publish is stopped via
// yomk::dds().debug().stop_pub(); topic registration is chained as
// yomk::dds().debug().topic(name).out_cb(cb)[.qos(qos)].print(), the topic list as
// yomk::dds().debug()[.rounds(n)][.interval(ms)].topics(), the single-topic details as
// yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].info(), the reverse
// lookup as yomk::dds().debug().type(name)[.rounds(n)][.interval(ms)].find_topics(),
// the publish example as yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].pub_example(),
// the JSON sample as yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].sample_to_json(),
// the publish as yomk::dds().debug().topic(name).payload(json)[.rounds(n)][.interval(ms)]
// [.repeat(ms)][.required(n)][.max_times(n)][.qos(qos)].publish(), the IDL struct dump as
// yomk::dds().debug().type(name)[.rounds(n)][.interval(ms)].interface_show(), the type-name
// list as yomk::dds().debug()[.rounds(n)][.interval(ms)].interfaces(), the node list as
// yomk::dds().debug()[.rounds(n)][.interval(ms)].nodes(), and the node details as
// yomk::dds().debug().node(name)[.rounds(n)][.interval(ms)].info().
// list/info/find share the convergence semantics: consecutive stableRounds unchanged
// snapshots, 0 clamped to defaults 5 rounds / 200ms. Query and publish responses carry
// structured packets (TopicInfo / TopicExampleInfo / TopicMessageInfo / TopicPublishInfo /
// NodeInfo / InterfaceInfo) instead of pre-rendered text; only the plain name-list
// surfaces (topics/find_topics/interfaces/nodes) stay StringArray.
// Full behavior: docs/features/debug-service.md
// @zh: 调试 API（YomkDdsDebugHandler 端点，已全链式化，等价 CLI：yomkdds）
// @zh: 均返回 yomk::payload::Response，且须先经
// @zh: yomk::dds().debug()[.domain/.udp_ds/.tcp_ds()].create() 创建调试节点，
// @zh: 退出经 yomk::dds().debug().quit()；主题登记为
// @zh: yomk::dds().debug().topic(name).out_cb(cb)[.qos(qos)].print()，主题清单为
// @zh: yomk::dds().debug()[.rounds(n)][.interval(ms)].topics()，单主题详情为
// @zh: yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].info()，类型反查为
// @zh: yomk::dds().debug().type(name)[.rounds(n)][.interval(ms)].find_topics()，发布示例为
// @zh: yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].pub_example()，JSON 样本为
// @zh: yomk::dds().debug().topic(name)[.rounds(n)][.interval(ms)].sample_to_json()，发布为
// @zh: yomk::dds().debug().topic(name).payload(json)[.rounds(n)][.interval(ms)][.repeat(ms)][.required(n)][.max_times(n)][.qos(qos)].publish()，
// @zh: 类型内省为 yomk::dds().debug().type(name)[.rounds(n)][.interval(ms)].interface_show()，
// @zh: 类型清单为 yomk::dds().debug()[.rounds(n)][.interval(ms)].interfaces()，节点清单为
// @zh: yomk::dds().debug()[.rounds(n)][.interval(ms)].nodes()，节点详情为
// @zh: yomk::dds().debug().node(name)[.rounds(n)][.interval(ms)].info()；
// @zh: 持续发布经 yomk::dds().debug().stop_pub() 停止（/stop_pub 无锁桥接控制面标志，
// @zh: publish() 阻塞期间仍可调用）；
// @zh: list/info/find 组共用收敛语义：连续 stableRounds 次快照不变即返回，0 钳制为默认 5 次/200ms；
// @zh: 查询与发布响应均为结构化包（TopicInfo / TopicExampleInfo / TopicMessageInfo /
// @zh: TopicPublishInfo / NodeInfo / InterfaceInfo），不再回预渲染文本；
// @zh: 仅纯名称清单（topics/find_topics/interfaces/nodes）保持 StringArray；
// @zh: 详见 docs/features/debug-service.md

/**
 * @brief Debug topic facet: carries the topicName opened by debug().topic(), the
 *        out_cb() output callback and qos() accumulator of the print() surface, the
 *        rounds()/interval() accumulators of the info()/pub_example()/
 *        sample_to_json() query surfaces, and the payload()/rounds()/interval()/
 *        repeat()/required()/max_times()/qos() accumulators of the publish() surface
 *        (all optional accumulators are order-free); terminated by print(), info(),
 *        pub_example(), sample_to_json() or publish(), the remaining topic sub-facets
 *        join it in later migration rounds
 */
// @zh: 调试主题分面：承载 debug().topic() 起始的主题名、print() 面的 out_cb() 输出回调与
// @zh: qos() 累积器，info()/pub_example()/sample_to_json() 查询面的 rounds()/interval() 累积器，
// @zh: 以及 publish() 面的 payload()/rounds()/interval()/repeat()/required()/max_times()/qos() 累积器
// @zh: （可选累积器次序不限），由 print()、info()、pub_example()、sample_to_json() 或 publish() 终结；
// @zh: 其余 topic 子分面在后续迁移批次并入
class DebugTopicBuilder
{
    std::string m_topicName;
    yomk::payload::dds::DDSDebugOutputFunc m_output;
    yomk::payload::dds::DDSQosProfile m_qos;
    uint32_t m_stableRounds = 0;  // info() 等查询首轮收敛次数；0 由节点层钳制为默认 5 次
    uint32_t m_intervalMs = 0;    // info() 等查询轮询间隔；0 由节点层钳制为默认 200ms
    std::string m_payload;        // publish() 载荷：payload() 置位
    bool m_hasPayload = false;    // publish() 必填载荷是否已累积
    uint32_t m_repeatMs = 0;      // publish() 持续发布周期；0 = 单次发布
    uint32_t m_requiredSubs = 0;  // publish() 订阅端门槛；0 = 自动收敛
    uint32_t m_maxTimes = 0;      // publish() 条数上限（含首发）；0 = 不限
public:
    explicit DebugTopicBuilder(std::string topicName)
        : m_topicName(std::move(topicName))
    {
    }
    /**
     * @brief Accumulate the output callback receiving one JSON text per message
     * @param[in] callback DDSDebugOutputFunc; delivered on the DDS reader thread, so
     *            it must be thread-safe and return quickly
     * @return Reference to self for chaining
     * @warning An empty callback is rejected by print()
     */
    // @zh: 累积输出回调，每收到一条消息投递一次 JSON 文本
    // @zh: callback DDSDebugOutputFunc，投递发生在 DDS reader 线程，须线程安全且快速返回
    // @zh: return 自身链式引用
    // @zh: warning 空回调由 print() 拒绝
    DebugTopicBuilder& out_cb(yomk::payload::dds::DDSDebugOutputFunc callback)
    {
        m_output = std::move(callback);
        return *this;
    }
    /**
     * @brief Accumulate the QoS profile of the dynamic subscription reader or publish writer
     * @param[in] qos DDSQosProfile; for print() all-sentinel keeps BEST_EFFORT+VOLATILE
     *            depth 1, for publish() all-sentinel keeps KEEP_LAST(1)+RELIABLE+
     *            TRANSIENT_LOCAL
     * @return Reference to self for chaining
     */
    // @zh: 累积动态订阅 reader 或发布 writer 的 QoS
    // @zh: qos DDSQosProfile；print() 全哨兵保持 BEST_EFFORT+VOLATILE depth 1，
    // @zh: publish() 全哨兵保持 KEEP_LAST(1)+RELIABLE+TRANSIENT_LOCAL
    // @zh: return 自身链式引用
    DebugTopicBuilder& qos(yomk::payload::dds::DDSQosProfile qos)
    {
        m_qos = std::move(qos);
        return *this;
    }
    /**
     * @brief Accumulate the convergence round count of the query/publish terminators
     * @param[in] rounds Consecutive unchanged discovery snapshots required; 0 is
     *            clamped by the node layer to the default 5
     * @return Reference to self for chaining
     * @note Applies to the discovery-driven terminators (info()/pub_example()/
     *       sample_to_json()/publish()); print() is a continuous subscription and
     *       ignores the convergence accumulators
     */
    // @zh: 累积查询/发布终结的收敛轮数
    // @zh: rounds 连续多少次快照不变即认为收敛；0 由节点层钳制为默认 5 次
    // @zh: return 自身链式引用
    // @zh: note 作用于发现驱动的终结（info()/pub_example()/sample_to_json()/publish()）；
    // @zh: print() 为持续订阅，不看收敛累积器
    DebugTopicBuilder& rounds(uint32_t rounds)
    {
        m_stableRounds = rounds;
        return *this;
    }
    /**
     * @brief Accumulate the discovery snapshot polling interval of the query/publish terminators
     * @param[in] intervalMs Polling interval in milliseconds; 0 is clamped by the
     *            node layer to the default 200ms
     * @return Reference to self for chaining
     * @note Applies to the discovery-driven terminators, same as rounds()
     */
    // @zh: 累积查询/发布终结的发现快照轮询间隔
    // @zh: intervalMs 轮询间隔（毫秒）；0 由节点层钳制为默认 200ms
    // @zh: return 自身链式引用
    // @zh: note 作用于发现驱动的终结，同 rounds()
    DebugTopicBuilder& interval(uint32_t intervalMs)
    {
        m_intervalMs = intervalMs;
        return *this;
    }
    /**
     * @brief Accumulate the JSON payload published by publish() (required by publish())
     * @param[in] json Payload text, same shape as the pub_example()/sample_to_json()
     *            template
     * @return Reference to self for chaining
     * @note Mandatory for publish() (validated on the first shot); the other terminators
     *       ignore it
     */
    // @zh: 累积 publish() 待发布的 JSON 载荷（publish() 必填）
    // @zh: json 载荷文本，形态同 pub_example()/sample_to_json() 模板
    // @zh: return 自身链式引用
    // @zh: note publish() 必填（首轮强校验）；其余终结不看它
    DebugTopicBuilder& payload(std::string json)
    {
        m_payload = std::move(json);
        m_hasPayload = true;
        return *this;
    }
    /**
     * @brief Accumulate the repeat interval of publish()
     * @param[in] repeatMs >0 keeps the publish chain alive and repeats every repeatMs
     *            until the stop flag or max_times() is reached; 0 = publish once
     * @return Reference to self for chaining
     * @note Applies to publish() only; stop a repeating publish through
     *       yomk::ctrl::dds::g_debugPubStop.stop() (async-signal-safe) and reset it with
     *       yomk::ctrl::dds::g_debugPubStop.reset() before a new session
     */
    // @zh: 累积 publish() 的持续发布周期
    // @zh: repeatMs >0 为持续发布（直到停止标志置位或发满 max_times() 条）；0 = 单次发布
    // @zh: return 自身链式引用
    // @zh: note 仅作用于 publish()；持续发布经 yomk::ctrl::dds::g_debugPubStop.stop() 停止（async-signal-safe），
    // @zh: 再次发起前宜先 yomk::ctrl::dds::g_debugPubStop.reset() 复位
    DebugTopicBuilder& repeat(uint32_t repeatMs)
    {
        m_repeatMs = repeatMs;
        return *this;
    }
    /**
     * @brief Accumulate the matched-subscriber gate of publish()
     * @param[in] requiredSubscribers Publish only after that many matched subscribers;
     *            0 = auto convergence
     * @return Reference to self for chaining
     * @note Applies to publish() only
     */
    // @zh: 累积 publish() 的订阅端门槛
    // @zh: requiredSubscribers 期望建匹配订阅端数：>0 达标才发布，0 = 自动收敛
    // @zh: return 自身链式引用
    // @zh: note 仅作用于 publish()
    DebugTopicBuilder& required(uint32_t requiredSubscribers)
    {
        m_requiredSubs = requiredSubscribers;
        return *this;
    }
    /**
     * @brief Accumulate the publish count cap of publish()
     * @param[in] maxTimes >0 caps the published messages including the first shot, then
     *            returns after a 200ms drain; 0 = no cap
     * @return Reference to self for chaining
     * @note Applies to publish() only
     */
    // @zh: 累积 publish() 的条数上限
    // @zh: maxTimes >0 发满该条数（含首轮）排空 200ms 后返回；0 = 不限
    // @zh: return 自身链式引用
    // @zh: note 仅作用于 publish()
    DebugTopicBuilder& max_times(uint32_t maxTimes)
    {
        m_maxTimes = maxTimes;
        return *this;
    }
    /**
     * @brief Register the topic-print observer, texts are delivered per message (request terminator)
     * @return Response; Invalid when YomkServer is not initialized or out_cb()
     *         was not accumulated
     * @note Discovery-driven deferred behavior: succeeds even when the topic has
     *       no writer yet and auto-subscribes once discovered; re-registering the
     *       same topic fails
     */
    // @zh: 登记调试主题，消息 JSON 文本逐条投递 out_cb() 回调（请求终结）
    // @zh: return Response；未初始化或未累积 out_cb() 回调时返回 Invalid
    // @zh: note 发现驱动的延迟行为：主题尚无发布者仍返回成功，发现后自动建订；重复登记同一主题返回错误
    yomk::payload::Response print()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        if (!m_output)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "out_cb() callback is required");
        }
        return yomk::server().url(yomk::url::dds::kDebugPrintTopic)
            .msg(yomk::msgs::dds::DebugPrintTopicRequest::shared(
                yomk::payload::dds::DebugPrintTopicRequest{std::move(m_topicName), std::move(m_output), std::move(m_qos)}))
            .request();
    }
    /**
     * @brief Query one topic's discovery details (request terminator)
     * @return Response carrying a TopicInfo packet: topicName/typeName/publisherCount/
     *         subscriptionCount plus the per-endpoint nodeName/GUID/structured QoS
     *         lists; an endpoint type with count 0 carries an empty list
     * @note Independent convergence query (rounds()/interval(), 0 clamped to
     *       5 rounds / 200ms) that does not depend on the query facet topics();
     *       fails when the topic has not been discovered
     */
    // @zh: 查询单主题的发现详情（请求终结）
    // @zh: return Response 携带 TopicInfo 包：主题名/类型名/收发计数与逐端点
    // @zh: nodeName/GUID/结构化 QoS 清单；count 为 0 的端点类型清单为空
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms），
    // @zh: 不依赖查询分面的 topics()；未发现主题返回错误
    yomk::payload::Response info()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugGetTopicInfo)
            .msg(yomk::msgs::dds::DebugGetTopicInfoRequest::shared(
                yomk::payload::dds::DebugGetTopicInfoRequest{std::move(m_topicName), m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief Query a publish example packet for the topic (request terminator)
     * @return Response carrying a TopicExampleInfo packet: topicName/typeName, the reflected
     *         interfaceInfo (root members plus the struct dependency closure) and json, the
     *         compact default-value template that is already a valid publish payload; IDL
     *         syntax, section headers and the publish command are rendered by the caller;
     *         Invalid when YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms); fails when the topic has not been discovered
     */
    // @zh: 按主题名查询发布示例包（请求终结）
    // @zh: return Response 携带 TopicExampleInfo 包：主题名/类型名、反射得到的 interfaceInfo（root 成员表
    // @zh: 加 struct 依赖闭包）与 json（紧凑默认值模板，本身即合法发布载荷）；IDL 语法、段标题与发布
    // @zh: 命令由调用方渲染；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms）；未发现主题返回错误
    yomk::payload::Response pub_example()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugGetTopicExample)
            .msg(yomk::msgs::dds::DebugGetTopicExampleRequest::shared(
                yomk::payload::dds::DebugGetTopicExampleRequest{std::move(m_topicName), m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief Query the topic's message description: type name + compact default-value JSON sample
     * @return Response carrying a TopicMessageInfo packet: topicName/typeName and json, the
     *         compact (single-line) sample of default values, which is itself a valid
     *         publish payload; Invalid when YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms); fails when the topic has not been discovered. Writing the sample to a
     *       file is a caller-side concern: no output path travels in the request
     */
    // @zh: 查询主题的消息描述：类型名 + 紧凑默认值 JSON 样本（请求终结）
    // @zh: return Response 携带 TopicMessageInfo 包：主题名/类型名与 json（紧凑单行默认值
    // @zh: 样本，本身即合法发布载荷）；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms）；未发现主题返回错误；
    // @zh: 是否落盘由调用方决定，请求负载不携带输出路径
    yomk::payload::Response sample_to_json()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugGetTopicMsg)
            .msg(yomk::msgs::dds::DebugGetTopicMsgRequest::shared(
                yomk::payload::dds::DebugGetTopicMsgRequest{std::move(m_topicName), m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief Publish the accumulated JSON payload to the topic (request terminator)
     * @return Response carrying a TopicPublishInfo packet in both single-shot and repeating
     *         modes: topicName plus total (first shot included, 1 for a single-shot publish)
     *         and failed (repeat-mode write failures); Invalid when YomkServer is not
     *         initialized or payload() was not accumulated
     * @note Blocking until the first-round convergence and, for RELIABLE peers, until
     *       acknowledgment; repeat() keeps the chain alive until the stop flag or
     *       max_times(). Stop a repeating publish through yomk::ctrl::dds::g_debugPubStop.stop()
     *       (async-signal-safe) and reset it with yomk::ctrl::dds::g_debugPubStop.reset() before a new
     *       session
     */
    // @zh: 按累积的 JSON 载荷发布到目标主题（请求终结）
    // @zh: return Response 携带 TopicPublishInfo 包（单次与持续模式均有）：主题名与 total（含首轮，
    // @zh: 单次发布即 1）、failed（持续模式的 write 失败数）；未初始化或未累积 payload() 载荷时返回 Invalid
    // @zh: note 阻塞至首轮收敛完成（RELIABLE 订阅端还等送达确认）；repeat() 使其持续至停止标志
    // @zh: 置位或发满 max_times()；持续发布经 yomk::ctrl::dds::g_debugPubStop.stop() 停止（async-signal-safe），
    // @zh: 再次发起前宜先 yomk::ctrl::dds::g_debugPubStop.reset() 复位
    yomk::payload::Response publish()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        if (!m_hasPayload)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "payload(json) is required");
        }
        return yomk::server().url(yomk::url::dds::kDebugStartPub)
            .msg(yomk::msgs::dds::DebugTopicPubRequest::shared(
                yomk::payload::dds::DebugTopicPubRequest{std::move(m_topicName), std::move(m_payload),
                    m_stableRounds, m_intervalMs, m_repeatMs, m_requiredSubs, m_maxTimes,
                    std::move(m_qos)}))
            .request();
    }
};

/**
 * @brief Debug type facet: carries the typeName opened by debug().type() and the
 *        rounds()/interval() convergence accumulators (order-free), terminated by
 *        find_topics() or interface_show(); the remaining type sub-facets join it
 *        in later migration rounds
 */
// @zh: 调试类型分面：承载 debug().type() 起始的类型名与 rounds()/interval() 收敛累积器
// @zh: （次序不限），find_topics() 或 interface_show() 终结；其余 type 子分面在后续迁移批次并入
class DebugTypeBuilder
{
    std::string m_typeName;
    uint32_t m_stableRounds = 0;  // 0 由节点层钳制为默认 5 次
    uint32_t m_intervalMs = 0;    // 0 由节点层钳制为默认 200ms
public:
    explicit DebugTypeBuilder(std::string typeName)
        : m_typeName(std::move(typeName))
    {
    }
    /**
     * @brief Accumulate the convergence round count
     * @param[in] rounds Consecutive unchanged discovery snapshots required; 0 is
     *            clamped by the node layer to the default 5
     * @return Reference to self for chaining
     */
    // @zh: 累积收敛轮数
    // @zh: rounds 连续多少次快照不变即认为收敛；0 由节点层钳制为默认 5 次
    // @zh: return 自身链式引用
    DebugTypeBuilder& rounds(uint32_t rounds)
    {
        m_stableRounds = rounds;
        return *this;
    }
    /**
     * @brief Accumulate the discovery snapshot polling interval
     * @param[in] intervalMs Polling interval in milliseconds; 0 is clamped by the
     *            node layer to the default 200ms
     * @return Reference to self for chaining
     */
    // @zh: 累积发现快照轮询间隔
    // @zh: intervalMs 轮询间隔（毫秒）；0 由节点层钳制为默认 200ms
    // @zh: return 自身链式引用
    DebugTypeBuilder& interval(uint32_t intervalMs)
    {
        m_intervalMs = intervalMs;
        return *this;
    }
    /**
     * @brief Reverse-lookup topics by data type name, exact match (request terminator)
     * @return Response carrying a StringArray packet, one topicName per line sorted by
     *         name; Invalid when YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms); fails when no topic matches the type, which surfaces type-name typos
     */
    // @zh: 按数据类型名反查主题列表，精确匹配（请求终结）
    // @zh: return Response 携带 StringArray 包，每行一个主题名（按名排序）；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms）；
    // @zh: 无匹配主题返回错误，可据此发现类型名拼写错误
    yomk::payload::Response find_topics()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugFindTopics)
            .msg(yomk::msgs::dds::DebugFindTopicsRequest::shared(
                yomk::payload::dds::DebugFindTopicsRequest{std::move(m_typeName), m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief Dump the reflected struct description of the accumulated data type (request terminator)
     * @return Response carrying an InterfaceInfo packet: root (the queried type, members in
     *         declaration order, each with id/name/typeName) plus dependencies (struct closure
     *         flattened and deduplicated in topological order, dependencies before their users,
     *         root excluded); Invalid when YomkServer is not initialized
     * @note Pure type introspection through TypeInformation -> TypeObject ->
     *       DynamicType, no subscription is created; only top-level struct types are
     *       supported, and the peer must publish XTypes TypeObject data (ROS2
     *       rmw_fastrtps endpoints do not). Named struct members keep a reference name and
     *       their definitions are expanded into dependencies (also through sequence/array
     *       element types); enum/union/bitset/alias members are never expanded, and a cycle
     *       stops the recursion. Same convergence semantics as find_topics(): rounds()/
     *       interval(), 0 clamped to 5 rounds / 200ms
     */
    // @zh: 按累积的类型名输出其 struct 反射描述（请求终结）
    // @zh: return Response 携带 InterfaceInfo 包：root（查询类型，成员按声明序，每项 id/name/typeName）
    // @zh: 与 dependencies（struct 依赖闭包，平铺去重、拓扑序（被依赖者在前）、不含 root）；未初始化返回 Invalid
    // @zh: note 经 TypeInformation → TypeObject → DynamicType 纯类型内省，不建订阅；
    // @zh: 仅支持顶层为 struct 的类型，且需对端提供 XTypes TypeObject（ROS2 rmw_fastrtps 端点不提供）；
    // @zh: 命名 struct 成员保留引用名，其定义展开进 dependencies（含序列/数组元素类型中的 struct）；
    // @zh: enum/union/bitset/alias 成员不展开，遇环停止递归
    // @zh: 收敛语义同 find_topics()：rounds()/interval()，0 钳制为 5 次/200ms
    yomk::payload::Response interface_show()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugShowInterface)
            .msg(yomk::msgs::dds::DebugShowInterfaceRequest::shared(
                yomk::payload::dds::DebugShowInterfaceRequest{std::move(m_typeName), m_stableRounds, m_intervalMs}))
            .request();
    }
};

/**
 * @brief Debug node facet: carries the participant name opened by debug().node() and the
 *        rounds()/interval() convergence accumulators (order-free), terminated by info()
 * @note The name identifies a remote participant of the domain, not the debug node itself
 *       (the debug node is unnamed)
 */
// @zh: 调试节点分面：承载 debug().node() 起始的参与者名与 rounds()/interval() 收敛累积器
// @zh: （次序不限），info() 终结
// @zh: note 该名指域内远端参与者，非调试节点自身（调试节点无名）
class DebugNodeBuilder
{
    std::string m_nodeName;
    uint32_t m_stableRounds = 0;  // 0 由节点层钳制为默认 5 次
    uint32_t m_intervalMs = 0;    // 0 由节点层钳制为默认 200ms
public:
    explicit DebugNodeBuilder(std::string nodeName)
        : m_nodeName(std::move(nodeName))
    {
    }
    /**
     * @brief Accumulate the convergence round count
     * @param[in] rounds Consecutive unchanged discovery snapshots required; 0 is
     *            clamped by the node layer to the default 5
     * @return Reference to self for chaining
     */
    // @zh: 累积收敛轮数
    // @zh: rounds 连续多少次快照不变即认为收敛；0 由节点层钳制为默认 5 次
    // @zh: return 自身链式引用
    DebugNodeBuilder& rounds(uint32_t rounds)
    {
        m_stableRounds = rounds;
        return *this;
    }
    /**
     * @brief Accumulate the discovery snapshot polling interval
     * @param[in] intervalMs Polling interval in milliseconds; 0 is clamped by the
     *            node layer to the default 200ms
     * @return Reference to self for chaining
     */
    // @zh: 累积发现快照轮询间隔
    // @zh: intervalMs 轮询间隔（毫秒）；0 由节点层钳制为默认 200ms
    // @zh: return 自身链式引用
    DebugNodeBuilder& interval(uint32_t intervalMs)
    {
        m_intervalMs = intervalMs;
        return *this;
    }
    /**
     * @brief Query the pub/sub topic lists of the accumulated participant (request terminator)
     * @return Response carrying a NodeInfo packet: nodeName plus publishers/subscribers, each
     *         a list of topicName/typeName endpoints deduplicated per topic and sorted by
     *         (topicName, typeName); Invalid when YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms); ownership is resolved by the endpoint GUID prefix, endpoints of
     *       same-name participants are merged, an empty list still means the participant
     *       was discovered, and a name never discovered fails after the convergence window
     */
    // @zh: 查询累积的参与者名的发布/订阅主题清单（请求终结）
    // @zh: return Response 携带 NodeInfo 包：节点名与 publishers/subscribers 两份端点清单，
    // @zh: 每项为主题名/类型名，按主题去重、以 (topicName, typeName) 排序；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms）；归属判定按端点 GUID 前缀，
    // @zh: 同名多参与者端点合并，空清单仍表示已发现，收敛窗口内始终不可见则返回错误
    yomk::payload::Response info()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugGetNodeInfo)
            .msg(yomk::msgs::dds::DebugGetNodeInfoRequest::shared(
                yomk::payload::dds::DebugGetNodeInfoRequest{std::move(m_nodeName), m_stableRounds, m_intervalMs}))
            .request();
    }
};

/**
 * @brief Debug facet: carries the optional domain()/udp_ds()/tcp_ds() creation
 *        accumulators plus the rounds()/interval() query accumulators
 *        (order-free), terminated by create()/quit() or by the query terminators
 *        topics()/interfaces()/nodes(), or hands over to the topic()/type()/node()
 *        sub-facets
 */
// @zh: 调试分面：承载可选的 domain()/udp_ds()/tcp_ds() 建点累积器与 rounds()/interval()
// @zh: 查询累积器（次序不限），create()/quit() 或查询终结 topics()/interfaces()/nodes() 收束，
// @zh: 或交出 topic()/type()/node() 子分面
class DebugBuilder
{
    uint32_t m_domainId = yomk::payload::dds::YomkDdsDefaultDomainId();                               // 缺省读 YOMKDDS_DDS_DOMAIN_ID
    std::string m_udpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultUdpDiscoverServers();  // 缺省经总开关读 YOMKDDS_UDP_DISCOVER_SERVERS
    std::string m_tcpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultTcpDiscoverServers();  // 缺省经总开关读 YOMKDDS_TCP_DISCOVER_SERVERS
    uint32_t m_stableRounds = 0;                                                                 // 0 由节点层钳制为默认 5 次
    uint32_t m_intervalMs = 0;                                                                   // 0 由节点层钳制为默认 200ms
public:
    /**
     * @brief Accumulate the DDS domain id
     * @param[in] domainId DDS domain id [0,232]
     * @return Reference to self for chaining
     */
    // @zh: 累积 DDS 域号（调试节点仅可观察同域端点）
    // @zh: domainId DDS 域号 [0,232]
    // @zh: return 自身链式引用
    DebugBuilder& domain(uint32_t domainId)
    {
        m_domainId = domainId;
        return *this;
    }
    /**
     * @brief Accumulate the UDP channel discovery-server locator aggregate
     * @param[in] locator "ip[:port]" aggregate, semicolon-separated for multiple servers
     * @return Reference to self for chaining
     */
    // @zh: 累积 UDP 通道发现服务器直配聚合串（语义同核心套件建点分面）
    // @zh: locator "ip[:port]" 聚合串，多 server 分号分隔
    // @zh: return 自身链式引用
    DebugBuilder& udp_ds(std::string locator)
    {
        m_udpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Accumulate the TCP channel discovery-server locator aggregate
     * @param[in] locator Same form as udp_ds()
     * @return Reference to self for chaining
     */
    // @zh: 累积 TCP 通道发现服务器直配聚合串
    // @zh: locator 形式同 udp_ds()
    // @zh: return 自身链式引用
    DebugBuilder& tcp_ds(std::string locator)
    {
        m_tcpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Accumulate the convergence rounds of the query terminator
     * @param[in] rounds Consecutive unchanged-snapshot rounds required; 0 is
     *            clamped to the default 5 by the node layer
     * @return Reference to self for chaining
     */
    // @zh: 累积查询终结的收敛轮次
    // @zh: rounds 连续快照不变所需轮次；0 由节点层钳制为默认 5 次
    // @zh: return 自身链式引用
    DebugBuilder& rounds(uint32_t rounds)
    {
        m_stableRounds = rounds;
        return *this;
    }
    /**
     * @brief Accumulate the snapshot polling interval of the query terminator
     * @param[in] intervalMs Polling interval in milliseconds; 0 is clamped to the
     *            default 200ms by the node layer
     * @return Reference to self for chaining
     */
    // @zh: 累积查询终结的快照轮询间隔
    // @zh: intervalMs 轮询间隔（毫秒）；0 由节点层钳制为默认 200ms
    // @zh: return 自身链式引用
    DebugBuilder& interval(uint32_t intervalMs)
    {
        m_intervalMs = intervalMs;
        return *this;
    }
    /**
     * @brief Create the debug node, one type-agnostic domain observer per process (request terminator)
     * @return Response; invalid locator input or out-of-range domainId fails with the reason echoed back
     * @note Single node model: at most one per process, delete it before re-creating.
     *       Unset accumulators keep the environment-variable defaults
     */
    // @zh: 创建调试节点（类型无关域观察者，请求终结）
    // @zh: return Response；domainId 越界 [0,232] 或直配串非法创建失败并回显原因
    // @zh: note 单节点模型：一个进程至多一个，重复创建须先删除；未累积项保持环境变量缺省
    yomk::payload::Response create()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugCreateNode)
            .msg(yomk::msgs::dds::DebugCreateNodeRequest::shared(
                yomk::payload::dds::DebugCreateNodeRequest{m_domainId, std::move(m_udpDiscoverServerLocator), std::move(m_tcpDiscoverServerLocator)}))
            .request();
    }
    /**
     * @brief Delete the debug node and destroy all its DDS entities (request terminator)
     * @return Response; fails when the debug node was not created
     * @note Destroy counterpart of create() on the same facet; named quit() rather
     *       than remove() because the debug node carries no name, which keeps the
     *       entry clear of the core suite's node(nodeName).remove() facet
     */
    // @zh: 删除调试节点并销毁其全部 DDS 实体（请求终结）
    // @zh: return Response；未创建时返回错误
    // @zh: note 与 create() 同分面的销毁对；命名 quit() 而非 remove()——调试节点无名，
    // @zh: 避免与核心套件 node(nodeName).remove() 入口混同
    yomk::payload::Response quit()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugDeleteNode).msg(nullptr).request();
    }
    /**
     * @brief Stop a repeating publish started by publish() (request terminator)
     * @return Response; always Succeeded when the server is initialized
     * @note Protocol bridge to the process-local ctrl flag: the endpoint never
     *       takes the service mutex, so it stays callable while publish() is
     *       blocking inside a repeat loop — the loop exits and the blocked
     *       publish() call returns with its total/failed counters. Same
     *       effect as yomk::ctrl::dds::g_debugPubStop.stop() in-process; usable
     *       from another process (frontend UI) through the client chain
     */
    // @zh: 停止 publish() 发起的持续发布（请求终结）
    // @zh: return Response；服务已初始化时恒 Succeeded
    // @zh: note 协议桥接到进程内控制面标志：端点不取服务互斥量，publish() 阻塞于持续
    // @zh: 循环期间仍可调用——循环退出后被阻塞的 publish() 调用带回 total/failed 计数；
    // @zh: 与同进程直调 yomk::ctrl::dds::g_debugPubStop.stop() 效果等价，远端（前端 UI）经
    // @zh: 客户端链路同样可用
    yomk::payload::Response stop_pub()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugStopPub).msg(nullptr).request();
    }
    /**
     * @brief Switch into the topic facet with the observed topic name
     * @param[in] topicName Topic to observe, must not be empty
     * @return Topic facet, terminated by print() or info()
     */
    // @zh: 切入主题分面并累积被观察的主题名
    // @zh: topicName 被观察主题名，不可为空
    // @zh: return 主题分面，经 print() 或 info() 终结
    DebugTopicBuilder topic(std::string topicName)
    {
        return DebugTopicBuilder(std::move(topicName));
    }
    /**
     * @brief Switch into the type facet with the queried data type name
     * @param[in] typeName Data type name to reverse-look up, exact match
     * @return Type facet, terminated by find_topics()
     */
    // @zh: 切入类型分面并累积被反查的数据类型名
    // @zh: typeName 反查用数据类型名，精确匹配
    // @zh: return 类型分面，经 find_topics() 终结
    DebugTypeBuilder type(std::string typeName)
    {
        return DebugTypeBuilder(std::move(typeName));
    }
    /**
     * @brief Switch into the node facet with the queried participant name
     * @param[in] nodeName Remote participant name to inspect, exact match
     * @return Node facet, terminated by info()
     */
    // @zh: 切入节点分面并累积被查询的参与者名
    // @zh: nodeName 被查询的远端参与者名，精确匹配
    // @zh: return 节点分面，经 info() 终结
    DebugNodeBuilder node(std::string nodeName)
    {
        return DebugNodeBuilder(std::move(nodeName));
    }
    /**
     * @brief List discovered topics in the domain with their full details, sorted (request terminator)
     * @return Response carrying a TopicInfoList packet: one TopicInfo per topic with
     *         topicName/typeName/publisherCount/subscriptionCount and the per-endpoint
     *         nodeName/GUID/structured QoS lists; remote writers and readers both
     *         recorded, the list may be empty
     * @note Convergence query: polls discovery snapshots every interval() until
     *       rounds() consecutive snapshots are unchanged; unset accumulators are
     *       clamped to 5 rounds / 200ms. Independent of the topic() sub-facet
     */
    // @zh: 列出域内已发现主题及其完整详情（按名排序，请求终结）
    // @zh: return Response 携带 TopicInfoList 包：每项 TopicInfo 含主题名/类型名/收发计数与逐端点
    // @zh: nodeName/GUID/结构化 QoS 清单；远端 writer 与 reader 均记录，列表可为空
    // @zh: note 收敛查询：每 interval() 轮询一次发现快照，连续 rounds() 次不变即返回；
    // @zh: 未累积时钳制为默认 5 次/200ms；与 topic() 子分面互不依赖
    yomk::payload::Response topics()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugListTopics)
            .msg(yomk::msgs::dds::DebugListTopicsRequest::shared(
                yomk::payload::dds::DebugListTopicsRequest{m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief List all discovered data type names, deduplicated and sorted (request terminator)
     * @return Response carrying a StringArray packet, one typeName per line; Invalid when
     *         YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms), the navigation companion of type(name).interface_show(); fails when
     *       the domain holds no type at all
     */
    // @zh: 列出发现缓存中出现的全部数据类型名（去重字典序，请求终结）
    // @zh: return Response 携带 StringArray 包，每行一个类型名；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms），
    // @zh: 是 type(name).interface_show() 的导航配套；域内无任何类型返回错误
    yomk::payload::Response interfaces()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugListInterfaces)
            .msg(yomk::msgs::dds::DebugListInterfacesRequest::shared(
                yomk::payload::dds::DebugListInterfacesRequest{m_stableRounds, m_intervalMs}))
            .request();
    }
    /**
     * @brief List the named participants discovered in the domain, sorted by name (request terminator)
     * @return Response carrying a StringArray packet, one participant name per line; Invalid
     *         when YomkServer is not initialized
     * @note Independent convergence query (rounds()/interval(), 0 clamped to 5 rounds /
     *       200ms); participants with an empty name and the ROS2 placeholder "/" are
     *       skipped, and the debug node itself never shows up in its own discovery
     *       callback, so the list may be empty
     */
    // @zh: 列出域内已发现的命名参与者（按名排序，请求终结）
    // @zh: return Response 携带 StringArray 包，每行一个参与者名；未初始化返回 Invalid
    // @zh: note 独立收敛查询（rounds()/interval()，0 钳制为 5 次/200ms）；空名与 ROS2 占位名 "/" 跳过，
    // @zh: 调试节点自身不在自身发现回调中，天然不列出；列表可为空
    yomk::payload::Response nodes()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kDebugListNodes)
            .msg(yomk::msgs::dds::DebugListNodesRequest::shared(
                yomk::payload::dds::DebugListNodesRequest{m_stableRounds, m_intervalMs}))
            .request();
    }
};

// ===== YomkDdsBagHandler — mcap bag record/replay =====
// yomk::dds().bag() covers the whole bag domain: the node lifecycle as
// yomk::dds().bag()[.domain/.udp_ds/.tcp_ds()].create() / yomk::dds().bag().quit(),
// recording as yomk::dds().bag().topics({...})[.out_dir/.max_size/.max_duration/
// .cache()].start_record(), conversion as
// yomk::dds().bag().in_bags({...}).out_cfg(path).convert(), and the bag directory
// facet as yomk::dds().bag().dir(bagDir) for info() / reindex() /
// [.rate/.topics/.loop/.offset/.delay/.wait_acked/.remaps/.read_ahead/.qos_file()]
// .start_play(). Every terminator returns yomk::payload::Response; start_record()/start_play() block
// the calling thread until finished or stopped via the yomk::bag* flags, and the
// bag node created by create() is required by start_record()/start_play().
// Full behavior: docs/features/bag-service.md
// @zh: Bag API（YomkDdsBagHandler 端点，已全链式化，等价 CLI：yomkdds bag）
// @zh: yomk::dds().bag() 覆盖整个 bag 域：节点生命周期为
// @zh: yomk::dds().bag()[.domain/.udp_ds/.tcp_ds()].create() / yomk::dds().bag().quit()，
// @zh: 录制为 yomk::dds().bag().topics({...})[.out_dir/.max_size/.max_duration/.cache()].start_record()，
// @zh: 转换为 yomk::dds().bag().in_bags({...}).out_cfg(path).convert()，bag 目录分面为
// @zh: yomk::dds().bag().dir(bagDir)，终结于 info() / reindex() /
// @zh: [.rate/.topics/.loop/.offset/.delay/.wait_acked/.remaps/.read_ahead/.qos_file()].start_play()；
// @zh: 终结均返回 yomk::payload::Response，start_record()/start_play() 阻塞至收尾或经 yomk::bag* 标志停止，
// @zh: 且须先经 create() 建 bag 节点；详见 docs/features/bag-service.md

/**
 * @brief Bag directory facet: carries the bag directory opened by bag().dir(),
 *        terminated by info()/reindex(); reopening it for playback accumulates the
 *        optional rate()/topics()/loop()/offset()/delay()/wait_acked()/remaps()/
 *        read_ahead()/qos_file() playback parameters (order-free) and terminates
 *        with the blocking start_play()
 * @note info()/reindex() are pure file operations needing no bag node; start_play()
 *       requires the bag node created by create()
 */
// @zh: Bag 目录分面：承载 bag().dir() 起始的 bag 目录，info()/reindex() 终结；
// @zh: 回放则在同一分面累积可选的 rate()/topics()/loop()/offset()/delay()/wait_acked()/
// @zh: remaps()/read_ahead()/qos_file() 参数（次序不限），start_play() 阻塞终结
// @zh: note info()/reindex() 为纯文件操作不经 bag 节点；start_play() 须先经 create() 建 bag 节点
class BagDirBuilder
{
    std::string m_bagDir;

    double m_playRate = 1.0;                                                // 缺省 1.0，须 >0
    std::vector<std::string> m_playTopics;                                  // 空 = 全部主题
    bool m_playLoop = false;                                                // true = 到尾回开头无限播放
    double m_playOffsetSec = 0.0;                                           // 相对 bag 起点的跳过秒数
    double m_playDelaySec = 0.0;                                            // 每轮开播延迟秒，须 >0
    int64_t m_playWaitAckedMs = -1;                                         // -1 不等确认 / 0 永等 / >0 每主题超时
    std::vector<std::string> m_playRemaps;                                  // "old:=new" 重映射规则
    size_t m_playReadAhead = yomk::payload::dds::kBagPlayReadAheadQueueSize;     // 预读队列深度，须 >=1
    std::string m_playQosFile;                                              // 空 = 不加载 QoS 覆盖文件
public:
    explicit BagDirBuilder(std::string bagDir)
        : m_bagDir(std::move(bagDir))
    {
    }
    /**
     * @brief Show the bag metadata (pure file read, request terminator)
     * @return Response carrying a BagInfo packet: the metadata.json fields (files,
     *         storageId, startTimeNs, durationNs, messageCount, topics with
     *         topicName/typeName/qos/messageCount) plus bagSizeBytes for the recursive
     *         directory size and serializationFormat; every displayed line, unit and
     *         19-column alignment is rendered by the caller; Invalid when YomkServer is
     *         not initialized
     * @note Does not need the bag node; fails when the path has no readable
     *       metadata.json
     */
    // @zh: 查看 bag 元信息（纯文件读的请求终结）
    // @zh: return Response 携带 BagInfo 包：metadata.json 字段（files/storageId/startTimeNs/
    // @zh: durationNs/messageCount/topics（topicName/typeName/qos/messageCount））与目录递归总
    // @zh: 字节 bagSizeBytes、单格式标识 serializationFormat；行标签、单位与 19 列对齐均由
    // @zh: 调用方渲染；未初始化返回 Invalid
    // @zh: note 不经 bag 节点（无须 create()）；路径无 metadata.json/解析失败返回错误
    yomk::payload::Response info()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagGetInfo)
            .msg(yomk::msgs::dds::BagInfoRequest::shared(yomk::payload::dds::BagInfoRequest{std::move(m_bagDir)}))
            .request();
    }
    /**
     * @brief Rebuild metadata.json from the bag's mcap shards (pure file op, request
     *        terminator)
     * @return Response; on success status == ResStatus::Succeeded with msg == "ok" and
     *         no data payload; Invalid when YomkServer is not initialized
     * @note Does not need the bag node; overwrites unconditionally, and bags without
     *       type metadata fall back to an empty type string
     */
    // @zh: 从 mcap 分片重建 metadata.json（纯文件操作的请求终结）
    // @zh: return Response；成功为 status == ResStatus::Succeeded（msg == "ok"，无数据载荷）；未初始化返回 Invalid
    // @zh: note 不经 bag 节点（无须 create()）；无条件覆盖写出；旧格式 bag（无 type 元数据）回退空串
    yomk::payload::Response reindex()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagReindex)
            .msg(yomk::msgs::dds::BagReindexRequest::shared(yomk::payload::dds::BagReindexRequest{std::move(m_bagDir)}))
            .request();
    }
    /**
     * @brief Accumulate the playback speed multiplier
     * @param[in] value >0 (2.0 = double speed, 0.5 = half speed); <=0 is rejected
     *            by the node
     * @return Reference to self for chaining
     */
    // @zh: 累积回放速率倍率
    // @zh: value 须 >0（2.0 两倍速、0.5 半倍速）；<=0 由节点层拒绝
    // @zh: return 自身链式引用
    BagDirBuilder& rate(double value)
    {
        m_playRate = value;
        return *this;
    }
    /**
     * @brief Accumulate the topic filter of the playback
     * @param[in] topics Empty = all bag topics; exact names must exist in the bag and
     *            one '*' wildcard item expands over the bag topic list
     * @return Reference to self for chaining
     */
    // @zh: 累积回放主题过滤清单
    // @zh: topics 空 = 全部；精确项须在 bag 清单否则报错，恰含一个 '*' 的通配项按 bag 清单展开
    // @zh: return 自身链式引用
    BagDirBuilder& topics(std::vector<std::string> topics)
    {
        m_playTopics = std::move(topics);
        return *this;
    }
    /**
     * @brief Replay from the beginning on reaching the end, forever
     * @return Reference to self for chaining
     */
    // @zh: 到尾即回开头无限播放（无参布尔开关）
    // @zh: return 自身链式引用
    BagDirBuilder& loop()
    {
        m_playLoop = true;
        return *this;
    }
    /**
     * @brief Accumulate the seconds to skip from the bag start
     * @param[in] sec Skipped on the read side (messages never enqueued, excluded from
     *            the closing statistics); negative is rejected by the node
     * @return Reference to self for chaining
     */
    // @zh: 累积从 bag 起点跳过的秒数
    // @zh: sec 在读侧跳过（不入队不计收尾统计）；负值由节点层拒绝
    // @zh: return 自身链式引用
    BagDirBuilder& offset(double sec)
    {
        m_playOffsetSec = sec;
        return *this;
    }
    /**
     * @brief Accumulate the start delay applied at the beginning of each loop
     * @param[in] sec >0; gives subscribers a matching window before the first message
     *            of every round
     * @return Reference to self for chaining
     */
    // @zh: 累积每轮开播延迟秒
    // @zh: sec 须 >0；每轮首条前先睡该秒数，为订阅端留匹配窗口
    // @zh: return 自身链式引用
    BagDirBuilder& delay(double sec)
    {
        m_playDelaySec = sec;
        return *this;
    }
    /**
     * @brief Accumulate the RELIABLE ack wait before exiting
     * @param[in] ms -1 = do not wait (default), 0 = wait forever (Ctrl+C interruptible),
     *            >0 = per-topic timeout; BEST_EFFORT topics are skipped
     * @return Reference to self for chaining
     */
    // @zh: 累积退出前等 RELIABLE 订阅端确认的毫秒数
    // @zh: ms -1 不等（缺省）/ 0 永远等（可 Ctrl+C 中断）/ >0 每主题超时；BEST_EFFORT 主题跳过
    // @zh: return 自身链式引用
    BagDirBuilder& wait_acked(int64_t ms)
    {
        m_playWaitAckedMs = ms;
        return *this;
    }
    /**
     * @brief Accumulate the topic remap rules
     * @param[in] remaps "old:=new" rules; an old name absent from the bag is silently
     *            ignored
     * @return Reference to self for chaining
     */
    // @zh: 累积主题重映射规则
    // @zh: remaps 为 "old:=new" 规则清单；old 不在 bag 中时静默无效
    // @zh: return 自身链式引用
    BagDirBuilder& remaps(std::vector<std::string> remaps)
    {
        m_playRemaps = std::move(remaps);
        return *this;
    }
    /**
     * @brief Accumulate the pre-read queue depth
     * @param[in] depth >=1; absorbs disk IO jitter on the read side, defaulting to
     *            kBagPlayReadAheadQueueSize (1000) when not accumulated
     * @return Reference to self for chaining
     */
    // @zh: 累积预读内存队列深度
    // @zh: depth 须 >=1，用于吸收磁盘 IO 抖动；未累积时用缺省 kBagPlayReadAheadQueueSize（1000）
    // @zh: return 自身链式引用
    BagDirBuilder& read_ahead(size_t depth)
    {
        m_playReadAhead = depth;
        return *this;
    }
    /**
     * @brief Accumulate the per-topic QoS override file
     * @param[in] path JSON keyed by bag topic name; precedence is file > bag snapshot >
     *            fallback; empty = no override file
     * @return Reference to self for chaining
     */
    // @zh: 累积按主题覆盖发布 QoS 的文件
    // @zh: path JSON，键 = bag 原主题名，值 = {reliability, durability}；优先级 文件 > bag 快照 > 回退；空 = 不加载
    // @zh: return 自身链式引用
    BagDirBuilder& qos_file(std::string path)
    {
        m_playQosFile = std::move(path);
        return *this;
    }
    /**
     * @brief Replay the bag on its recorded timeline (blocking request terminator)
     * @return Response carrying a PlayResult packet: bagDir plus topics, one BagTopicStat
     *         per pre-scanned topic (topicName as published after remaps, typeName,
     *         count, bytes; a topic never reached reports 0/0); the directory line and
     *         the "topic: N messages / M bytes" lines are rendered by the caller;
     *         Invalid when YomkServer is not initialized
     * @note Blocks the calling thread until all messages are played or stops through
     *       yomk::ctrl::dds::g_bagPlayStop (async-signal-safe); pause/resume/rate at runtime via
     *       yomk::ctrl::dds::g_bagPlayPaused/Resume/SetRate, call yomk::ctrl::dds::bagPlayReset() before reuse;
     *       requires the bag node created by create(), and legacy bags without type
     *       metadata are rejected
     */
    // @zh: 按录制时间轴回放该 bag（阻塞至播毕或停止的请求终结）
    // @zh: return Response 携带 PlayResult 包：bagDir + topics（bag 预扫序，每项 BagTopicStat：
    // @zh: topicName（应用 remap 后的发布名）/typeName/条数/字节；未播到的主题计 0/0）；
    // @zh: 目录行与 "topic: N 条 / M 字节" 行由调用方渲染；未初始化返回 Invalid
    // @zh: note 阻塞调用线程至全部播毕或经 yomk::ctrl::dds::g_bagPlayStop 停止（async-signal-safe）；
    // @zh: 运行时经 yomk::ctrl::dds::g_bagPlayPaused/Resume/SetRate 控制，复用前先 yomk::ctrl::dds::bagPlayReset()；
    // @zh: 须先经 create() 建 bag 节点；旧格式 bag（type 空串）拒播
    yomk::payload::Response start_play()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagStartPlay)
            .msg(yomk::msgs::dds::BagStartPlayRequest::shared(
                yomk::payload::dds::BagStartPlayRequest{std::move(m_bagDir), m_playRate, std::move(m_playTopics),
                    m_playLoop, m_playOffsetSec, m_playDelaySec, m_playWaitAckedMs,
                    std::move(m_playRemaps), m_playReadAhead, std::move(m_playQosFile)}))
            .request();
    }
};

/**
 * @brief Bag facet: carries the optional domain()/udp_ds()/tcp_ds() creation
 *        accumulators, the topics()/out_dir()/max_size()/max_duration()/cache()
 *        record accumulators and the in_bags()/out_cfg() convert accumulators
 *        (order-free), terminated by create()/quit()/start_record()/convert();
 *        dir() hands out the bag-directory sub-facet
 */
// @zh: Bag 分面：承载可选的 domain()/udp_ds()/tcp_ds() 建点累积器，
// @zh: topics()/out_dir()/max_size()/max_duration()/cache() 录制累积器，
// @zh: 以及 in_bags()/out_cfg() 转换累积器（次序不限），
// @zh: create()/quit()/start_record()/convert() 收束；dir() 交出 bag 目录子分面
class BagBuilder
{
    uint32_t m_domainId = yomk::payload::dds::YomkDdsDefaultDomainId();                               // 缺省读 YOMKDDS_DDS_DOMAIN_ID
    std::string m_udpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultUdpDiscoverServers();  // 缺省经总开关读 YOMKDDS_UDP_DISCOVER_SERVERS
    std::string m_tcpDiscoverServerLocator = yomk::payload::dds::YomkDdsDefaultTcpDiscoverServers();  // 缺省经总开关读 YOMKDDS_TCP_DISCOVER_SERVERS

    std::vector<std::string> m_recordTopics;
    bool m_hasRecordTopics = false;        // topics() 必填标记：未累积即终结返回错误
    std::string m_recordOutDir;            // 空 = 缺省时间戳目录名
    uint64_t m_recordMaxSize = 0;          // 单分片字节上限，0=不分片
    uint64_t m_recordMaxDurationSec = 0;   // 单分片时长上限秒，0=不分片
    uint64_t m_recordCacheSize = 0;        // 写缓存双缓冲字节，0=直写

    std::vector<std::string> m_convertInBags;
    bool m_hasConvertInBags = false;       // in_bags() 必填标记：未累积即终结返回错误
    std::string m_convertOutCfg;
    bool m_hasConvertOutCfg = false;       // out_cfg() 必填标记：未累积即终结返回错误
public:
    /**
     * @brief Accumulate the DDS domain id
     * @param[in] domainId DDS domain id [0,232]; only same-domain endpoints are recorded
     * @return Reference to self for chaining
     */
    // @zh: 累积 DDS 域号（bag 节点仅可录制同域端点）
    // @zh: domainId DDS 域号 [0,232]
    // @zh: return 自身链式引用
    BagBuilder& domain(uint32_t domainId)
    {
        m_domainId = domainId;
        return *this;
    }
    /**
     * @brief Accumulate the UDP channel discovery-server locator aggregate
     * @param[in] locator "ip[:port]" aggregate, semicolon-separated for multiple servers
     * @return Reference to self for chaining
     */
    // @zh: 累积 UDP 通道发现服务器直配聚合串（语义同核心套件建点分面）
    // @zh: locator "ip[:port]" 聚合串，多 server 分号分隔
    // @zh: return 自身链式引用
    BagBuilder& udp_ds(std::string locator)
    {
        m_udpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Accumulate the TCP channel discovery-server locator aggregate
     * @param[in] locator Same form as udp_ds()
     * @return Reference to self for chaining
     */
    // @zh: 累积 TCP 通道发现服务器直配聚合串
    // @zh: locator 形式同 udp_ds()
    // @zh: return 自身链式引用
    BagBuilder& tcp_ds(std::string locator)
    {
        m_tcpDiscoverServerLocator = std::move(locator);
        return *this;
    }
    /**
     * @brief Create the bag node (mcap record/replay), one per process (request terminator)
     * @return Response; invalid locator input or out-of-range domainId fails with the
     *         reason echoed back
     * @note Single node model: at most one per process, delete it before re-creating.
     *       Unset accumulators fall back to the class defaults, which read
     *       YOMKDDS_DDS_DOMAIN_ID and the gated YOMKDDS_UDP/TCP_DISCOVER_SERVERS
     */
    // @zh: 创建 bag 节点（mcap 录制回放），单进程至多一个（请求终结）
    // @zh: return Response；直配串非法或 domainId 越界创建失败并回显原因
    // @zh: note 单节点模型：重复创建须先删除；未累积项回退类内缺省（读 YOMKDDS_DDS_DOMAIN_ID
    // @zh: 与开关门控的 YOMKDDS_UDP/TCP_DISCOVER_SERVERS）
    yomk::payload::Response create()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagCreateNode)
            .msg(yomk::msgs::dds::BagCreateNodeRequest::shared(
                yomk::payload::dds::BagCreateNodeRequest{m_domainId, std::move(m_udpDiscoverServerLocator), std::move(m_tcpDiscoverServerLocator)}))
            .request();
    }
    /**
     * @brief Delete the bag node and destroy all its DDS entities (request terminator)
     * @return Response; fails when the bag node was not created
     * @note Destroy counterpart of create() on the same facet; named quit() rather than
     *       remove() because the bag node carries no name, which keeps the entry clear
     *       of the core suite's node(nodeName).remove() facet
     */
    // @zh: 删除 bag 节点并销毁其全部 DDS 实体（请求终结）
    // @zh: return Response；未创建时返回错误
    // @zh: note 与 create() 同分面的销毁对；命名 quit() 而非 remove()——bag 节点无名，
    // @zh: 与核心套件具名节点 node(nodeName).remove() 分开
    yomk::payload::Response quit()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagDeleteNode).msg(nullptr).request();
    }
    /**
     * @brief Stop a recording session started by start_record() (request terminator)
     * @return Response; always Succeeded when the server is initialized
     * @note Protocol bridge to the process-local ctrl flag: the endpoint never
     *       takes the service mutex, so it stays callable while start_record() is
     *       blocking inside its loop — the loop finalizes and the blocked
     *       start_record() call returns with the per-topic stats
     */
    // @zh: 停止 start_record() 发起的录制（请求终结）
    // @zh: return Response；服务已初始化时恒 Succeeded
    // @zh: note 协议桥接到进程内控制面标志：端点不取服务互斥量，start_record() 阻塞期间仍可
    // @zh: 调用——录制收尾返回，被阻塞的 start_record() 调用带回逐主题统计
    yomk::payload::Response stop_record()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagStopRecord).msg(nullptr).request();
    }
    /** @brief Pause a recording session (request terminator; write path freezes per message) */
    // @zh: 暂停录制（请求终结；订阅写路径逐条冻结）
    yomk::payload::Response pause_record()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagPauseRecord).msg(nullptr).request();
    }
    /** @brief Resume a paused recording session (request terminator; the write path continues) */
    // @zh: 恢复暂停的录制（请求终结；订阅写路径继续落盘）
    yomk::payload::Response resume_record()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagResumeRecord).msg(nullptr).request();
    }
    /** @brief Stop a playing session started by start_play() (request terminator) */
    // @zh: 停止 start_play() 发起的回放（请求终结）
    yomk::payload::Response stop_play()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagStopPlay).msg(nullptr).request();
    }
    /** @brief Pause a playing session (request terminator; freezes the timeline) */
    // @zh: 暂停回放（请求终结；冻结时间轴）
    yomk::payload::Response pause_play()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagPausePlay).msg(nullptr).request();
    }
    /** @brief Resume a paused playing session (request terminator; re-anchors the time base) */
    // @zh: 恢复暂停的回放（请求终结；重锚时间基准）
    yomk::payload::Response resume_play()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagResumePlay).msg(nullptr).request();
    }
    /**
     * @brief Set the playback rate multiplier (request terminator; takes effect on subsequent scheduling)
     * @param[in] rate Rate multiplier, must be > 0 (2.0 double speed, 0.5 half speed)
     * @return Response; Failed with "invalid playback rate" when rate <= 0
     */
    // @zh: 设置回放速率倍率（请求终结；即时作用于后续消息调度）
    // @zh: rate 倍率，必须 > 0（2.0 两倍速、0.5 半倍速）；rate<=0 返回 eNo invalid playback rate
    yomk::payload::Response set_play_rate(double rate)
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kBagSetPlayRate)
            .msg(yomk::msgs::dds::BagPlayRateRequest::shared(yomk::payload::dds::BagPlayRateRequest{rate}))
            .request();
    }
    /**
     * @brief Open the bag-directory sub-facet for the given existing bag
     * @param[in] bagDir Bag directory to read/replay; must contain a readable
     *            metadata.json for info()/reindex(); empty is rejected by the node
     * @return Sub-facet carrying the directory, terminated by info()/reindex(),
     *         or reopened with the playback accumulators and terminated by start_play()
     * @note info()/reindex() are pure file operations on that directory needing no bag
     *       node; start_play() requires the bag node
     */
    // @zh: 以既有 bag 目录切入 bag 目录子分面（info/reindex/start_play 共用）
    // @zh: bagDir 待读取/回放的 bag 目录；info()/reindex() 须有可读 metadata.json，空串由节点层拒绝
    // @zh: return 承载该目录的子分面，info()/reindex() 终结；或累积回放参数后由 start_play() 终结
    // @zh: note info()/reindex() 为纯文件操作不经 bag 节点；start_play() 须先建 bag 节点
    BagDirBuilder dir(std::string bagDir)
    {
        return BagDirBuilder(std::move(bagDir));
    }
    /**
     * @brief Accumulate the topic list to record (required before start_record())
     * @param[in] topics At least 1; one '*' wildcard item expands over the discovery
     *            snapshot; unmatched/wildcard-less-no-publisher items fail wholesale
     * @return Reference to self for chaining
     */
    // @zh: 累积待录制主题清单（终结前必填）
    // @zh: topics 至少 1 个；恰含一个 '*' 的通配项按发现快照展开；未命中/无效项整体报错
    // @zh: return 自身链式引用
    BagBuilder& topics(std::vector<std::string> topics)
    {
        m_recordTopics = std::move(topics);
        m_hasRecordTopics = true;
        return *this;
    }
    /**
     * @brief Accumulate the output bag directory
     * @param[in] dir Relative or absolute path; empty = timestamped default
     *            bag_<...>; an existing directory fails
     * @return Reference to self for chaining
     */
    // @zh: 累积录制输出 bag 目录（落盘目录，区别于读取既有 bag 的 dir() 子分面）
    // @zh: dir 相对/绝对均可，空 = 缺省时间戳名 bag_<...>，已存在报错
    // @zh: return 自身链式引用
    BagBuilder& out_dir(std::string dir)
    {
        m_recordOutDir = std::move(dir);
        return *this;
    }
    /**
     * @brief Accumulate the per-shard size threshold in bytes
     * @param[in] bytes >0 rolls bag_N.mcap once the shard reaches it; 0 = no split;
     *            below 1024 bytes fails (checked by the node)
     * @return Reference to self for chaining
     */
    // @zh: 累积单分片字节上限（写满滚动 bag_N.mcap）；0=不分片，过小由节点层校验报错
    // @zh: bytes 单分片最大字节数
    // @zh: return 自身链式引用
    BagBuilder& max_size(uint64_t bytes)
    {
        m_recordMaxSize = bytes;
        return *this;
    }
    /**
     * @brief Accumulate the per-shard duration threshold in seconds
     * @param[in] sec >0 rolls bag_N.mcap once the shard spans longer; 0 = no split;
     *            whichever of max_size()/max_duration() hits first wins
     * @return Reference to self for chaining
     */
    // @zh: 累积单分片时长上限秒数（自本分片首条消息起算）；0=不分片
    // @zh: sec 单分片最大时长秒；与 max_size() 同用时先到先分
    // @zh: return 自身链式引用
    BagBuilder& max_duration(uint64_t sec)
    {
        m_recordMaxDurationSec = sec;
        return *this;
    }
    /**
     * @brief Accumulate the write-cache double-buffer size in bytes
     * @param[in] bytes >0 copies each callback payload into a queue drained by a
     *            writer thread (full cache drops new messages); 0 = direct write
     * @return Reference to self for chaining
     */
    // @zh: 累积写缓存双缓冲字节数；>0 回调拷贝入队由独立线程写盘（满则丢新并计数），0=每条直写
    // @zh: bytes 写缓存字节数
    // @zh: return 自身链式引用
    BagBuilder& cache(uint64_t bytes)
    {
        m_recordCacheSize = bytes;
        return *this;
    }
    /**
     * @brief Record the accumulated topics into an mcap bag (blocking request terminator)
     * @return Response carrying a RecordResult packet: bagDir plus topics, one
     *         BagTopicStat per recorded topic (topicName/typeName/count/bytes in recording
     *         order, wildcard items already expanded); the directory line and the
     *         "topic: N messages / M bytes" lines are rendered by the caller; Invalid when
     *         YomkServer is not initialized or topics() was not accumulated
     * @note Blocks the calling thread until recording finishes or stops through
     *       yomk::ctrl::dds::g_bagRecordStop (async-signal-safe); call yomk::ctrl::dds::bagRecordReset()
     *       before reuse; requires the bag node created by create()
     */
    // @zh: 按累积的主题清单与阈值录制到 mcap bag（阻塞至录制收尾的请求终结）
    // @zh: return Response 携带 RecordResult 包：bagDir 与逐主题 BagTopicStat（主题名/原始
    // @zh: 类型名/条数/字节，保持录制清单顺序、通配项已展开）；目录行与 "topic: N 条 / M 字节"
    // @zh: 行由调用方渲染；未初始化或未累积 topics() 返回 Invalid
    // @zh: note 阻塞调用线程至录制收尾或经 yomk::ctrl::dds::g_bagRecordStop 停止（async-signal-safe）；
    // @zh: 复用前先 yomk::ctrl::dds::bagRecordReset() 复位；须先经 create() 建 bag 节点
    yomk::payload::Response start_record()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        if (!m_hasRecordTopics)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "topics are required");
        }
        return yomk::server().url(yomk::url::dds::kBagStartRecord)
            .msg(yomk::msgs::dds::BagStartRecordRequest::shared(
                yomk::payload::dds::BagStartRecordRequest{std::move(m_recordTopics), std::move(m_recordOutDir),
                    m_recordMaxSize, m_recordMaxDurationSec, m_recordCacheSize}))
            .request();
    }
    /**
     * @brief Accumulate the input bag directories to convert (required before convert())
     * @param[in] bagDirs At least 1 existing bag directory; duplicates are rejected by
     *            the node (re-merging the same directory would double-write messages)
     * @return Reference to self for chaining
     */
    // @zh: 累积待转换的输入 bag 目录清单（convert() 前必填）
    // @zh: bagDirs 至少 1 个已存在的 bag 目录；重复目录由节点层拒绝（同名目录重复归并会双写消息）
    // @zh: return 自身链式引用
    BagBuilder& in_bags(std::vector<std::string> bagDirs)
    {
        m_convertInBags = std::move(bagDirs);
        m_hasConvertInBags = true;
        return *this;
    }
    /**
     * @brief Accumulate the output configuration file to convert with (required before
     *        convert())
     * @param[in] path JSON file whose top-level output_bags array holds one entry per
     *            output bag (each entry needs a non-empty "uri")
     * @return Reference to self for chaining
     */
    // @zh: 累积转换使用的输出配置文件（convert() 前必填）
    // @zh: path JSON 文件，顶层 output_bags 数组每条目描述一个输出 bag（须含非空 "uri"）
    // @zh: return 自身链式引用
    BagBuilder& out_cfg(std::string path)
    {
        m_convertOutCfg = std::move(path);
        m_hasConvertOutCfg = true;
        return *this;
    }
    /**
     * @brief Filter/trim/merge the accumulated input bags into new bags per the
     *        accumulated config (request terminator)
     * @return Response carrying a ConvertResult packet: bags, one ConvertedBagStat per
     *         output entry (uri/messageCount/byteCount/topicCount in output_bags config
     *         order); the "converted <uri>: N messages / M bytes / K topics" lines are
     *         rendered by the caller; Invalid when YomkServer is not initialized or
     *         in_bags()/out_cfg() were not accumulated
     * @note Pure file operation: no bag node needed; multi-input merge is globally
     *       ordered by logTime, CDR bytes and timestamps are passed through untouched,
     *       a cross-input type mismatch on the same topic fails, and already produced
     *       outputs are kept on failure
     */
    // @zh: 按累积的输入清单与输出配置过滤/裁剪/归并输入为新 bag（请求终结）
    // @zh: return Response 携带 ConvertResult 包：bags 与 output_bags 条目一一对应
    // @zh: （ConvertedBagStat：uri/条数/字节/通道数，保持配置序）；"converted <uri>: N messages /
    // @zh: M bytes / K topics" 行由调用方渲染；未初始化或未累积 in_bags()/out_cfg() 返回 Invalid
    // @zh: note 纯文件操作不经 bag 节点（无须 create()）；多输入按 logTime 全局归并，
    // @zh: 透传原始 CDR 字节与时间戳不反序列化；同主题跨输入类型不一致报错，失败不回滚已产生输出
    yomk::payload::Response convert()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        if (!m_hasConvertInBags)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "in_bags are required");
        }
        if (!m_hasConvertOutCfg)
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "out_cfg(path) is required");
        }
        return yomk::server().url(yomk::url::dds::kBagConvert)
            .msg(yomk::msgs::dds::BagConvertRequest::shared(
                yomk::payload::dds::BagConvertRequest{std::move(m_convertInBags), std::move(m_convertOutCfg)}))
            .request();
    }
};

/**
 * @brief Domain entry builder: the core communication, debug and bag facets are
 *        mounted here
 */
// @zh: 域入口 Builder：核心通信、调试与 Bag 三个套件的分面挂载于此
class Builder
{
public:
    /**
     * @brief Switch into the node creation facet with the unique node name
     * @param[in] nodeName Unique node name, must not be empty
     * @return Node creation facet, terminated by create()
     */
    // @zh: 切入节点创建分面并累积节点唯一名
    // @zh: nodeName 节点唯一名，不可为空
    // @zh: return 节点创建分面，经 create() 终结
    NodeBuilder node(std::string nodeName)
    {
        return NodeBuilder(std::move(nodeName));
    }

    /**
     * @brief Switch into the debug facet (type-agnostic domain observer)
     * @return Debug facet, terminated by create()/quit() or by the query terminator topics()
     * @note The debug node itself carries no name — node(name) on that facet
     *       refers to remote participants of the domain in later rounds
     */
    // @zh: 切入调试分面（类型无关域观察者）
    // @zh: return 调试分面，经 create()/quit() 或查询终结 topics() 收束
    // @zh: note 调试节点自身无名——该分面上的 node(name) 指域内远端参与者
    DebugBuilder debug()
    {
        return DebugBuilder{};
    }

    /**
     * @brief Switch into the bag facet (mcap record/replay)
     * @return Bag facet, terminated by create() (quit() joins it in a later round)
     * @note The bag node itself carries no name; the facet accumulators keep the
     *       same defaults as the former variadic macro
     */
    // @zh: 切入 Bag 分面（mcap 录制回放）
    // @zh: return Bag 分面，经 create() 终结（quit() 在后续批次并入）
    // @zh: note bag 节点自身无名；分面累积器的缺省语义同原可变尾参宏
    BagBuilder bag()
    {
        return BagBuilder{};
    }

    /**
     * @brief Query the extension version (read terminator)
     * @return Response carrying a String packet ("YomkDds v<version>");
     *         returns Invalid if YomkServer is not initialized
     * @note Unpacking and printing the version string are the caller's
     *       responsibility (the former macro did both internally)
     */
    // @zh: 查询扩展版本（读终结）
    // @zh: return Response 携带 String 包（"YomkDds v<版本号>"）；未初始化返回 Invalid
    // @zh: note 版本串的解包与打印由调用方自行处理（原宏内部代做）
    yomk::payload::Response version()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kGetVersion).msg(nullptr).request();
    }

    /**
     * @brief Switch into the XML profiles loading facet with an explicit path
     * @param[in] xmlPath Explicit path, relative or absolute
     * @return XML loading facet, terminated by load_cfg()
     */
    // @zh: 切入 XML profiles 加载分面并累积显式路径
    // @zh: xmlPath 显式路径（相对/绝对均可）
    // @zh: return XML 加载分面，经 load_cfg() 终结
    XmlBuilder xml(std::string xmlPath)
    {
        return XmlBuilder(std::move(xmlPath));
    }

    /**
     * @brief Load the default Fast DDS XML profiles file (request terminator)
     * @return Response; success requires status == Succeeded, failure details in msg;
     *         returns Invalid if YomkServer is not initialized
     * @note Default path reads YOMKDDS_XML_PROFILE_PATH gated by
     *       YOMKDDS_USE_XML_PROFILE=true; empty path skips loading silently.
     *       Must be called before node creation; a later successful call replaces
     *       the cache wholesale. Success only proves the file parses — profiles
     *       apply via the three-level extraction chain when nodes are created
     */
    // @zh: 加载缺省 Fast DDS XML profiles 文件（请求终结）
    // @zh: return Response，成功判定 status == Succeeded，失败原因读 msg；未初始化返回 Invalid
    // @zh: note 缺省路径经总开关 YOMKDDS_USE_XML_PROFILE=true 读取 YOMKDDS_XML_PROFILE_PATH，
    // @zh: 空串由调用方静默跳过加载；须在建点前调用；再次成功调用整体替换缓存；
    // @zh: 成功仅证明文件可解析，profiles 在后续建点时按三级提取链叠加
    yomk::payload::Response load_cfg()
    {
        if (!requireServer())
        {
            return yomk::payload::Response(yomk::payload::ResStatus::Invalid, "YomkServer is not initialized");
        }
        return yomk::server().url(yomk::url::dds::kLoadCfg)
            .msg(yomk::msgs::dds::LoadCfgRequest::shared(yomk::payload::dds::LoadCfgRequest{}))
            .request();
    }
};
}  // namespace yomk::detail::dds

namespace yomk
{
/**
 * @brief YomkDds core communication domain entry: starting point for chained calls
 * @return detail::dds::Builder (by value, for single-expression chained calls only)
 * @note Thread-safe, non-blocking
 */
// @zh: YomkDds 核心通信域入口：链式调用的起点
// @zh: return detail::dds::Builder（按值，仅用于单表达式链式调用）
// @zh: note 线程安全，非阻塞
inline detail::dds::Builder dds()
{
    return detail::dds::Builder{};
}
}  // namespace yomk
