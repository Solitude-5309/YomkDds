# YomkDds 核心通信服务（逐端点渐进登记）
# 纪律：扩展服务不做隐式发现——使用方须显式 server().srv(YomkDdsHandler).create()
# 注册（见 test/test_dds.py）；框架只拉起 5 个内置服务。
# 调用方推荐优先使用 dds 域 builder（dds().version() 等）：builder 终结内部走
# _facade.api_request 统一请求链路，屏蔽 URL 之下的路由细节。
# 端点登记进度（9 端点，每步一个接口）：
#   [x] /get_version   —— 版本查询（纯查询，不碰 DDS）
#   [x] /load_cfg      —— XML profiles 加载（解析校验 + 缓存 raw 串，不建 DDS 资源）
#   [x] /create_node   —— 节点创建（域号校验 + 锁内查重 + 建点登记）
#   [x] /delete_node   —— 节点删除（锁内查表 + teardown 释放 + 移除登记）
#   [x] /create_pub_topic —— 发布主题注册（锁内查表 + 委托节点层建 writer）
#   [x] /create_sub_topic —— 订阅主题注册（锁内查表 + 委托节点层建 reader/回调）
#   [x] /publish —— 同步发布一条消息（锁内查表 + 委托节点层 write）
#   [x] /loan —— 借出发布缓冲（锁内查表 + 委托节点层借出；绑定缺借出通道恒失败）
#   [x] /return_loan —— 归还未发布的借出缓冲（锁内查表 + 委托节点层归还；绑定缺归还通道恒失败）
import threading

from yomk.server import YomkService
from yomk.msgs.server import ResStatus, Response
from yomk.msgs import String, unpack
from yomk.msgs.dds import (CreateNodeRequest, CreatePubTopicRequest,
                           CreateSubTopicRequest, LoadCfgRequest, LoanRequest,
                           LoanSample, PublishRequest, ReturnLoanRequest)
from yomk.url.dds import (CREATE_NODE_DESC, CREATE_PUB_TOPIC_DESC,
                          CREATE_SUB_TOPIC_DESC, DELETE_NODE_DESC,
                          LOAD_CFG_DESC, LOAN_DESC, PUBLISH_DESC,
                          RETURN_LOAN_DESC)
from yomk.log import log

from .FastDDSNode import FastDDSNode
from .FastDDSXmlHelper import ParticipantQosSpec


class YomkDdsHandler(YomkService):
    def __init__(self, server):
        super().__init__(server)
        self.set_name("/YomkDdsHandler")
        # 节点登记表：name -> FastDDSNode（进程内登记，delete_node 端点消费）
        self._nodes = {}
        # XML profiles 缓存：load_cfg 端点整体替换（节点层 QoS 提取链吃 raw
        # 串而非文件路径；空=建点跳过 XML 提取）
        self._xml_cache = ""
        # 保护查重-建点-登记与查表-删除临界区及 XML 缓存写入（绑定工厂惰性
        # 初始化非线程安全，须串行建删点）
        self._node_lock = threading.Lock()

    def init(self):
        self.install_func("/get_version", self.get_version)
        self.install_func("/load_cfg", self.load_cfg,
                          LoadCfgRequest.TYPE_NAME, LOAD_CFG_DESC)
        self.install_func("/create_node", self.create_node,
                          CreateNodeRequest.TYPE_NAME, CREATE_NODE_DESC)
        self.install_func("/delete_node", self.delete_node,
                          String.TYPE_NAME, DELETE_NODE_DESC)
        self.install_func("/create_pub_topic", self.create_pub_topic,
                          CreatePubTopicRequest.TYPE_NAME, CREATE_PUB_TOPIC_DESC)
        self.install_func("/create_sub_topic", self.create_sub_topic,
                          CreateSubTopicRequest.TYPE_NAME, CREATE_SUB_TOPIC_DESC)
        self.install_func("/publish", self.publish,
                          PublishRequest.TYPE_NAME, PUBLISH_DESC)
        self.install_func("/loan", self.loan,
                          LoanRequest.TYPE_NAME, LOAN_DESC)
        self.install_func("/return_loan", self.return_loan,
                          ReturnLoanRequest.TYPE_NAME, RETURN_LOAN_DESC)
        log().tag("YomkDdsHandler::init").info(
            "install func [ /get_version /load_cfg /create_node /delete_node"
            " /create_pub_topic /create_sub_topic /publish /loan"
            " /return_loan ] to ", self.get_name())
        return 0

    def get_version(self, pkg):
        # 版本查询终结：纯查询不碰 DDS，忽略载荷
        # （None / 任意包均成功）；data 为 "YomkDds v<版本号>" 字符串。
        # 版本号单一来源 yomk.dds.__init__.__version__，调用期延迟导入避开循环 import
        from yomk.dds import __version__
        return Response(ResStatus.Succeeded, "ok", f"YomkDds v{__version__}")

    def load_cfg(self, pkg):
        # XML profiles 加载终结：载荷为 LoadCfgRequest。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 路径非空
        # → 文件可读 → 内容非空 → load_XML_profiles_file 解析（rc 整值回显）
        # → 锁内缓存 raw 串（整体替换）。
        # 成功仅证明文件可解析；缓存供建点时三级提取链消费（接线随后续端点段）。
        # import fastdds 延迟到函数内（解析校验须绑定工厂；纯查询路径零开销）
        r = unpack(pkg, LoadCfgRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        path = r.msg.xml_path
        if not path:
            log().tag("YomkDdsHandler::load_cfg").error("xml path is empty")
            return Response(ResStatus.Failed, "xml path is empty")
        try:
            with open(path, "r") as f:
                xml = f.read()
        except OSError:
            log().tag("YomkDdsHandler::load_cfg").error(
                "xml file [", path, "] not readable")
            return Response(ResStatus.Failed,
                            f"xml file [{path}] not readable")
        if not xml:
            log().tag("YomkDdsHandler::load_cfg").error(
                "xml file [", path, "] is empty")
            return Response(ResStatus.Failed, f"xml file [{path}] is empty")
        import fastdds

        rc = fastdds.DomainParticipantFactory.get_instance(
        ).load_XML_profiles_file(path)
        if rc != fastdds.RETCODE_OK:
            log().tag("YomkDdsHandler::load_cfg").error(
                "load_XML_profiles_file [", path, "] failed, rc=", rc)
            return Response(
                ResStatus.Failed,
                f"load_XML_profiles_file [{path}] failed, rc={rc}")
        with self._node_lock:
            self._xml_cache = xml
        log().tag("YomkDdsHandler::load_cfg").info(
            "xml profiles [", path, "] loaded")
        return Response(ResStatus.Succeeded, "ok")

    def create_node(self, pkg):
        # 节点创建终结：载荷为 CreateNodeRequest。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 节点名非空
        # → 域号 [0,232]（负值同拦）→ 锁内查重 → 建点 → 登记。
        # 建点失败显式 teardown 回收资源（节点层失败不内部回滚）。
        # 直配串空 = 不直配；load_cfg 缓存的 XML 串经节点层三级提取链打底
        # （按节点名 profile → 默认档 → 全落空重置 DEFAULT）。
        r = unpack(pkg, CreateNodeRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        name = r.msg.node_name
        if not name:
            return Response(ResStatus.Failed, "node name is empty")
        if not 0 <= r.msg.domain_id <= 232:
            return Response(ResStatus.Failed,
                            f"domainId [{r.msg.domain_id}] out of valid range [0,232]")
        with self._node_lock:
            if name in self._nodes:
                return Response(ResStatus.Failed, f"node [{name}] already exists")
            node = FastDDSNode()
            spec = ParticipantQosSpec(xml=self._xml_cache,
                                      udp_server_spec=r.msg.udp_discover_server_locator,
                                      tcp_server_spec=r.msg.tcp_discover_server_locator)
            err = node.set_domain_id(r.msg.domain_id, name, spec)
            if err:
                node.teardown()
                log().tag("YomkDdsHandler::create_node").error(
                    "create node [", name, "] failed: ", err or "setDomainId error")
                return Response(ResStatus.Failed,
                                f"create node [{name}] failed: {err or 'setDomainId error'}")
            self._nodes[name] = node
        log().tag("YomkDdsHandler::create_node").info(
            "node [", name, "] created")
        return Response(ResStatus.Succeeded, "ok")

    def delete_node(self, pkg):
        # 节点删除终结：载荷为框架 String 包（节点名在 value 字段）。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查表
        # → 未知名失败（回显与日志一致）→ 存在则 teardown 释放后移除登记。
        # 无名字校验（空名查表自然失败）；teardown 失败保留登记可重试，
        # 与建点失败显式回收同口径。
        r = unpack(pkg, String)
        if not r:
            return Response(ResStatus.Failed, r.error)
        name = r.msg.value
        with self._node_lock:
            node = self._nodes.get(name)
            if node is None:
                log().tag("YomkDdsHandler::delete_node").error(
                    "node [", name, "] not exists")
                return Response(ResStatus.Failed, f"node [{name}] not exists")
            node.teardown()
            del self._nodes[name]
        log().tag("YomkDdsHandler::delete_node").info(
            "node [", name, "] deleted")
        return Response(ResStatus.Succeeded, "ok")

    def create_pub_topic(self, pkg):
        # 发布主题注册终结：载荷为 CreatePubTopicRequest（type 为消息类型
        # 实例引用，服务端持有；Python 引用语义无所有权转移问题）。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查节点表
        # → 未知名失败（回显与日志一致）→ 委托节点层注册（失败逐字回显）。
        r = unpack(pkg, CreatePubTopicRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        with self._node_lock:
            node = self._nodes.get(r.msg.node_name)
            if node is None:
                log().tag("YomkDdsHandler::create_pub_topic").error(
                    "node [", r.msg.node_name, "] not exists")
                return Response(ResStatus.Failed,
                                f"node [{r.msg.node_name}] not exists")
            if not node.create_pub_topic(r.msg.topic_name, r.msg.type,
                                         r.msg.qos):
                log().tag("YomkDdsHandler::create_pub_topic").error(
                    "createPubTopic [", r.msg.topic_name, "] failed on node [",
                    r.msg.node_name, "]")
                return Response(
                    ResStatus.Failed,
                    f"createPubTopic [{r.msg.topic_name}] failed on node "
                    f"[{r.msg.node_name}]")
        return Response(ResStatus.Succeeded, "ok")

    def create_sub_topic(self, pkg):
        # 订阅主题注册终结：载荷为 CreateSubTopicRequest（type 为消息类型
        # 实例引用；callback 经订阅路径逐条投递）。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查节点表
        # → 未知名失败（回显与日志一致）→ 委托节点层注册（失败逐字回显）。
        r = unpack(pkg, CreateSubTopicRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        with self._node_lock:
            node = self._nodes.get(r.msg.node_name)
            if node is None:
                log().tag("YomkDdsHandler::create_sub_topic").error(
                    "node [", r.msg.node_name, "] not exists")
                return Response(ResStatus.Failed,
                                f"node [{r.msg.node_name}] not exists")
            if not node.create_sub_topic(r.msg.topic_name, r.msg.type,
                                         r.msg.callback, r.msg.qos):
                log().tag("YomkDdsHandler::create_sub_topic").error(
                    "createSubTopic [", r.msg.topic_name, "] failed on node [",
                    r.msg.node_name, "]")
                return Response(
                    ResStatus.Failed,
                    f"createSubTopic [{r.msg.topic_name}] failed on node "
                    f"[{r.msg.node_name}]")
        return Response(ResStatus.Succeeded, "ok")

    def publish(self, pkg):
        # 同步发布终结：载荷为 PublishRequest（data 为消息实例，借用语义：
        # 同步写入，caller 保留并自行管理其生命周期）。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查节点表
        # → 未知名失败（回显与日志一致）→ 委托节点层发布（失败逐字回显）。
        r = unpack(pkg, PublishRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        with self._node_lock:
            node = self._nodes.get(r.msg.node_name)
            if node is None:
                log().tag("YomkDdsHandler::publish").error(
                    "node [", r.msg.node_name, "] not exists")
                return Response(ResStatus.Failed,
                                f"node [{r.msg.node_name}] not exists")
            if not node.publish(r.msg.topic_name, r.msg.data):
                log().tag("YomkDdsHandler::publish").error(
                    "publish [", r.msg.topic_name, "] failed on node [",
                    r.msg.node_name, "]")
                return Response(
                    ResStatus.Failed,
                    f"publish [{r.msg.topic_name}] failed on node "
                    f"[{r.msg.node_name}]")
        return Response(ResStatus.Succeeded, "ok")

    def loan(self, pkg):
        # 借出发布缓冲终结：载荷为 LoanRequest。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查节点表
        # → 未知名失败（回显与日志一致）→ 委托节点层借出（None 即失败逐字
        # 回显，日志附回退提示）→ 成功组装 LoanSample 响应负载（样本经
        # /publish 发布或 /return_loan 归还）。
        r = unpack(pkg, LoanRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        with self._node_lock:
            node = self._nodes.get(r.msg.node_name)
            if node is None:
                log().tag("YomkDdsHandler::loan").error(
                    "node [", r.msg.node_name, "] not exists")
                return Response(ResStatus.Failed,
                                f"node [{r.msg.node_name}] not exists")
            sample = node.loan(r.msg.topic_name)
            if sample is None:
                log().tag("YomkDdsHandler::loan").error(
                    "loan [", r.msg.topic_name, "] failed on node [",
                    r.msg.node_name, "] (非 plain 类型或池耗尽，回退普通发布)")
                return Response(ResStatus.Failed,
                                f"loan [{r.msg.topic_name}] failed on node "
                                f"[{r.msg.node_name}]")
        return Response(ResStatus.Succeeded, "ok", LoanSample(sample=sample))

    def return_loan(self, pkg):
        # 归还未发布的借出缓冲终结：载荷为 ReturnLoanRequest（sample 为 /loan
        # 借出的样本；归还成功后指针即失效）。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 锁内查节点表
        # → 未知名失败（回显与日志一致）→ 委托节点层归还（失败逐字回显）。
        r = unpack(pkg, ReturnLoanRequest)
        if not r:
            return Response(ResStatus.Failed, r.error)
        with self._node_lock:
            node = self._nodes.get(r.msg.node_name)
            if node is None:
                log().tag("YomkDdsHandler::return_loan").error(
                    "node [", r.msg.node_name, "] not exists")
                return Response(ResStatus.Failed,
                                f"node [{r.msg.node_name}] not exists")
            if not node.return_loan(r.msg.topic_name, r.msg.sample):
                log().tag("YomkDdsHandler::return_loan").error(
                    "returnLoan [", r.msg.topic_name, "] failed on node [",
                    r.msg.node_name, "]")
                return Response(
                    ResStatus.Failed,
                    f"returnLoan [{r.msg.topic_name}] failed on node "
                    f"[{r.msg.node_name}]")
        return Response(ResStatus.Succeeded, "ok")
