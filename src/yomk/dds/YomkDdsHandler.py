# YomkDds 核心通信服务（逐端点渐进登记）
# 纪律：扩展服务不做隐式发现——使用方须显式 server().srv(YomkDdsHandler).create()
# 注册（见 test/test_dds.py）；框架只拉起 5 个内置服务。
# 调用方推荐优先使用 dds 域 builder（dds().version() 等）：builder 终结内部走
# _facade.api_request 统一请求链路，屏蔽 URL 之下的路由细节。
# 端点登记进度（9 端点，每步一个接口）：
#   [x] /get_version   —— 版本查询（纯查询，不碰 DDS）
#   [x] /create_node   —— 节点创建（域号校验 + 锁内查重 + 建点登记）
#   [ ] /load_cfg /delete_node /create_pub_topic /create_sub_topic
#       /publish /loan /return_loan —— 待后续接口计划段
import threading

from yomk.server import YomkService
from yomk.msgs.server import ResStatus, Response
from yomk.msgs import unpack
from yomk.msgs.dds import CreateNodeRequest
from yomk.url.dds import CREATE_NODE_DESC
from yomk.log import log

from .FastDDSNode import FastDDSNode
from .FastDDSXmlHelper import ParticipantQosSpec


class YomkDdsHandler(YomkService):
    def __init__(self, server):
        super().__init__(server)
        self.set_name("/YomkDdsHandler")
        # 节点登记表：name -> FastDDSNode（进程内登记，delete_node 端点后续消费）
        self._nodes = {}
        # XML profiles 缓存：load_cfg 端点后续接线，现阶段恒空串（空=建点跳过 XML 提取）
        self._xml_cache = ""
        # 保护查重-建点-登记临界区（绑定工厂惰性初始化非线程安全，须串行建点）
        self._node_lock = threading.Lock()

    def init(self):
        self.install_func("/get_version", self.get_version)
        self.install_func("/create_node", self.create_node,
                          CreateNodeRequest.TYPE_NAME, CREATE_NODE_DESC)
        log().tag("YomkDdsHandler::init").info(
            "install func [ /get_version /create_node ] to ", self.get_name())
        return 0

    def get_version(self, pkg):
        # 版本查询终结：纯查询不碰 DDS，忽略载荷
        # （None / 任意包均成功）；data 为 "YomkDds v<版本号>" 字符串。
        # 版本号单一来源 yomk.dds.__init__.__version__，调用期延迟导入避开循环 import
        from yomk.dds import __version__
        return Response(ResStatus.Succeeded, "ok", f"YomkDds v{__version__}")

    def create_node(self, pkg):
        # 节点创建终结：载荷为 CreateNodeRequest。
        # 校验链：载荷类型守卫（判假文案由框架 unpack 生成）→ 节点名非空
        # → 域号 [0,232]（负值同拦）→ 锁内查重 → 建点 → 登记。
        # 建点失败显式 teardown 回收资源（节点层失败不内部回滚）。
        # 直配串空 = 不直配；XML 提取随 load_cfg 端点接线，现阶段 spec.xml 恒空。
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
