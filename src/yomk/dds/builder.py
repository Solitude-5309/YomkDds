# dds 域 builder（与框架各域 builder.py 同构）。
# 扩展 API 形态纪律：
#   1. builder 是模块自己的 API——只封装本模块自有接口，不重复框架通用请求链路；
#   2. builder 为可选件，可以不写；不提供时须在本域 __init__ 或 url 常量池注释中
#      写明统一请求调用形态，并说明各 URL 常量的功能作用，保证使用方无 builder
#      也有文档可循；
#   3. 推荐优先使用框架封装好的统一请求接口（屏蔽 URL 之下的路由细节）：
#        server().url(GET_VERSION).msg(None).request()
#      builder 终结仅作模块自有便捷入口。
# 终结方法随各接口计划段逐步追加（内部仍走 _facade.api_request）：
#   version()                    —— 版本查询（/get_version，纯查询不碰 DDS）
#   load_cfg()                   —— XML profiles 加载（/load_cfg，缺省路径经 env 回落，须建点前调用）
#   xml(path).load_cfg()         —— XML profiles 加载显式路径形态（/load_cfg，路径直用不读 env）
#   node(name).domain(d).udp_ds(loc).tcp_ds(loc).create()
#                                —— 节点创建（/create_node，NodeBuilder 链式累积器）
#   node(name).remove()          —— 节点删除（/delete_node，与 create() 构销对）
#   node(name).topic(t)[.type(tp)][.qos(q)].create_pub()
#                                —— 发布主题注册（/create_pub_topic，TopicBuilder 链式累积器）
#   node(name).topic(t)[.type(tp)][.qos(q)].sub_cb(cb).create_sub()
#                                —— 订阅主题注册（/create_sub_topic，callback 必填）
#   node(name).topic(t).data(d).publish()
#                                —— 同步发布一条消息（/publish，主题须先注册）
#   node(name).topic(t).loan()
#                                —— 借出发布缓冲（/loan，唯一非 Response 终结，
#                                返回样本判空即失败判定；绑定缺借出通道恒 None）
#   node(name).topic(t)[.sample(s)].return_loan()
#                                —— 归还未发布的借出缓冲（/return_loan，
#                                Response 终结；归还成功后样本指针即失效；
#                                绑定缺归还通道恒失败）
from yomk.msgs.server import ResStatus, Response as _Response
from yomk.server import _facade
from yomk.msgs import String, unpack
from yomk.msgs.dds import (CreateNodeRequest, CreatePubTopicRequest,
                           CreateSubTopicRequest, LoadCfgRequest, LoanRequest,
                           LoanSample, PublishRequest, ReturnLoanRequest)
from yomk.url.dds import (CREATE_NODE, CREATE_PUB_TOPIC, CREATE_SUB_TOPIC,
                          DELETE_NODE, GET_VERSION, LOAD_CFG, LOAN, PUBLISH,
                          RETURN_LOAN)


class XmlBuilder:
    # XML profiles 加载分面：承载 xml(path) 累积的显式路径，load_cfg() 终结。
    def __init__(self, xml_path):
        self._xml_path = xml_path

    def load_cfg(self):
        # 显式路径终结：路径直用不读环境变量缺省（相对/绝对均可）；
        # 须建点前调用，成功仅证明文件可解析
        return _facade.api_request(LOAD_CFG,
                                   LoadCfgRequest(xml_path=self._xml_path))


class NodeBuilder:
    # 单节点创建链式累积器：dds().node(name).domain(d).udp_ds(loc).tcp_ds(loc).create()
    # 链式方法返回 self；create() 组装 CreateNodeRequest 走统一请求链路。
    def __init__(self, node_name):
        self._name = node_name
        # None = 构造期读环境变量缺省（CreateNodeRequest 语义）；显式传参直用
        self._domain_id = None
        self._udp_locator = None   # 空串 = 不直配
        self._tcp_locator = None

    def domain(self, domain_id):
        # 目标域号 [0,232]
        self._domain_id = domain_id
        return self

    def udp_ds(self, locator):
        # UDP discovery server 直配聚合串 "ip[:port];ip[:port]"（缺省端口 11811）
        self._udp_locator = locator
        return self

    def tcp_ds(self, locator):
        # TCP discovery server 直配聚合串（格式同上，port 为 TCP 监听口）。
        # 差异告知：绑定缺 TCPv4 传输描述符，建点成功但实际连通待 XML profiles
        # 提供 TCPv4 传输或绑定升级；UDP 直配完整可用
        self._tcp_locator = locator
        return self

    def create(self):
        # 建点终结：未显式传入的项由 CreateNodeRequest 构造期读环境变量缺省
        req = CreateNodeRequest(node_name=self._name, domain_id=self._domain_id,
                                udp_discover_server_locator=self._udp_locator,
                                tcp_discover_server_locator=self._tcp_locator)
        return _facade.api_request(CREATE_NODE, req)

    def remove(self):
        # 删除节点终结：载荷为框架 String 包（节点名）；与 create() 构销对
        return _facade.api_request(DELETE_NODE, String(self._name))

    def topic(self, topic_name):
        # 主题端点链式入口：切入 TopicBuilder 分面（承载节点名与主题名）
        return TopicBuilder(self._name, topic_name)


class TopicBuilder:
    # 主题端点链式累积器：dds().node(name).topic(t)[.type(tp)][.qos(q)]
    # [链式终结四选一].create_pub() / .sub_cb(cb).create_sub() /
    # [.data(d)].publish() / .loan() / [.sample(s)].return_loan()
    # 链式累积方法返回 self
    def __init__(self, node_name, topic_name):
        self._node_name = node_name
        self._topic_name = topic_name
        self._type = None        # 消息类型实例（XxxPubSubType()）；None = 未累积
        self._qos = None         # DDSQosProfile；None = 全哨兵（构造期缺省）
        self._callback = None    # 订阅回调；None = 未累积（create_sub 必填）
        self._data = None        # 待发送消息实例；None = 未累积（节点层失败）
        self._sample = None      # 待归还借出样本；None = 未累积（节点层失败）

    def type(self, t):
        # 累积消息类型实例（XxxPubSubType()）：服务端持有引用，成败与否
        # 调用后 caller 不再依赖其生命周期（对齐所有权移交语义）
        self._type = t
        return self

    def qos(self, q):
        # 累积端点 QoS 描述 DDSQosProfile：全哨兵 = Fast DDS 默认底座，
        # ROS2 底座用 DDSQosProfile.ros2_default_publisher() 等
        self._qos = q
        return self

    def create_pub(self):
        # 发布主题注册终结：未累积 type/qos 时由请求构造期缺省
        # （type None → 节点层失败逐字回显；qos None → 全哨兵）
        req = CreatePubTopicRequest(node_name=self._node_name,
                                    topic_name=self._topic_name,
                                    type=self._type, qos=self._qos)
        return _facade.api_request(CREATE_PUB_TOPIC, req)

    def sub_cb(self, cb):
        # 累积订阅回调：每收到一条消息调用一次；消息实例仅回调期间有效
        # （复用接收缓冲，下一条到达即覆盖）。create_sub() 必填项
        self._callback = cb
        return self

    def create_sub(self):
        # 订阅主题注册终结：callback 必填（未累积直接 Invalid 不发请求）；
        # 未累积 type/qos 时由请求构造期缺省
        if self._callback is None:
            return _Response(ResStatus.Invalid, "sub_cb() callback is required")
        req = CreateSubTopicRequest(node_name=self._node_name,
                                    topic_name=self._topic_name,
                                    type=self._type, callback=self._callback,
                                    qos=self._qos)
        return _facade.api_request(CREATE_SUB_TOPIC, req)

    def data(self, d):
        # 累积待发送消息实例（借用语义：publish 同步写入，caller 保留引用，
        # write 返回后 caller 自行管理其生命周期）
        self._data = d
        return self

    def publish(self):
        # 发布终结：向已注册发布主题同步发送一条消息；未累积 data 不做
        # builder 侧拦截（对齐公共行为），由节点层失败逐字回显
        req = PublishRequest(node_name=self._node_name,
                             topic_name=self._topic_name, data=self._data)
        return _facade.api_request(PUBLISH, req)

    def loan(self):
        # 借出发布缓冲终结（唯一非 Response 终结）：返回借出样本，判空即
        # 失败判定；样本经 data()...publish() 发布，每次 write 后即被中间件
        # 收回，须重新借出。绑定未暴露可用借出通道时（服务端借出恒失败）
        # 恒返回 None——业务判空回退普通发布路径
        resp = _facade.api_request(
            LOAN, LoanRequest(node_name=self._node_name,
                              topic_name=self._topic_name))
        if resp.status != ResStatus.Succeeded or resp.data is None:
            return None
        r = unpack(resp.data, LoanSample)
        return r.msg.sample if r else None

    def sample(self, s):
        # 累积待归还的借出样本（/loan 借出；归还成功后指针即失效，不得再
        # 访问——已发布的样本不经此归还，发布即交回中间件）
        self._sample = s
        return self

    def return_loan(self):
        # 归还未发布的借出缓冲终结：未累积 sample 不做 builder 侧拦截
        # （对齐公共行为），由节点层失败逐字回显。绑定缺归还通道时归还
        # 恒失败（借出恒失败场景下亦无样本可归还）
        req = ReturnLoanRequest(node_name=self._node_name,
                                topic_name=self._topic_name,
                                sample=self._sample)
        return _facade.api_request(RETURN_LOAN, req)


class DdsBuilder:
    def version(self):
        # dds 版本查询终结：
        # 纯查询不碰 DDS，返回 Response，data 位为 "YomkDds v<版本>" 字符串
        return _facade.api_request(GET_VERSION, None)

    def load_cfg(self):
        # XML profiles 加载终结：路径由 LoadCfgRequest 构造期读环境变量缺省
        # （总开关门控）；须建点前调用，成功仅证明文件可解析
        return _facade.api_request(LOAD_CFG, LoadCfgRequest())

    def node(self, node_name):
        # 节点创建链式入口：每次新实例，禁止缓存复用
        return NodeBuilder(node_name)

    def xml(self, xml_path):
        # XML profiles 加载链式入口：切入分面并累积显式路径（相对/绝对均可）
        return XmlBuilder(xml_path)


def dds():
    # dds 域链式入口（builder 禁止缓存复用）
    return DdsBuilder()
