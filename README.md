# YomkDds —— YomkServerPy 扩展（dds 域，yomk 命名空间并入形态）

本仓库为 YomkServerPy 的第三方扩展：**独立仓库只写
`yomk/msgs/dds/`（消息类型）、`yomk/dds/`（运行时服务）与
`yomk/url/dds/`（URL 常量池）三个目录**，
安装到框架 site-packages 后按 PEP 420 命名空间与框架子包平级合并。
命名总则：域 `dds`、公开入口 `dds()`、URL 常量归 `yomk.url.dds`
且不带 dds 前缀。

## 文档

完整文档位于 [docs/](docs/README.md)（文档中心：体系说明 + 总导航），分两大册：

| 册 | 入口 | 内容 |
|---|---|---|
| 功能文档 | [docs/features/README.md](docs/features/README.md) | YomkDds 提供哪些功能：能力清单、参数约束、错误与边界行为 |
| 用户使用手册 | [docs/manual/README.md](docs/manual/README.md) | 手把手教程：环境搭建、快速开始、进阶主题、环境变量参考 |

全部小文档索引：

| 功能文档（features/） | 用户使用手册（manual/） |
|---|---|
| [核心通信](docs/features/core-communication.md) | [环境搭建与编译安装](docs/manual/setup-and-build.md) |
| [Loan 借出零拷贝](docs/features/loan-zero-copy.md) | [安装 IDL 自定义类型](docs/manual/idl-type-install.md) |
| [QoS 配置](docs/features/qos-profiles.md) | [快速开始](docs/manual/quick-start.md) |
| [发现服务器](docs/features/discovery-server.md) | [发布订阅进阶教程](docs/manual/pub-sub-tutorial.md) |
| [XML profiles 配置](docs/features/xml-profiles.md) | [Loan 零拷贝教程](docs/manual/loan-tutorial.md) |
| [ROS2 互通](docs/features/ros2-interop.md) | [QoS 配置教程](docs/manual/qos-tutorial.md) |
| | [发现服务器与跨域互通教程](docs/manual/discovery-server-tutorial.md) |
| | [XML profiles 配置教程](docs/manual/xml-profiles-tutorial.md) |
| | [ROS2 互通教程](docs/manual/ros2-interop-tutorial.md) |
| | [环境变量与公共配置参考](docs/manual/env-vars-reference.md) |

## 目录结构

```text
YomkDdsPython/                  # 扩展仓库根
├── src/yomk/                   # 扩展源树（与框架同构：只写自己的叶子目录）
│   ├── msgs/dds/               # 消息子包（并入框架 yomk.msgs 命名空间段；载荷结构随各接口逐步登记）
│   │   ├── __init__.py             #   载荷登记进度注释（msg 守卫用 kName 类属性）
│   │   └── py.typed
│   ├── dds/                    # 运行时域子包（并入框架 yomk 命名空间段，与框架各域同构：builder + 类型桩）
│   │   ├── __init__.py             #   try/except 导入 _version + 导出 dds/DdsBuilder/NodeBuilder/YomkDdsHandler
│   │   ├── __init__.pyi            #   类型桩
│   │   ├── _version.py.in          #   版本模板（CMake configure_file 生成 _version.py）
│   │   ├── builder.py              #   dds 域 builder（可选件：只封装本模块自有接口）
│   │   ├── builder.pyi             #   类型桩
│   │   ├── YomkDdsHandler.py       #   核心通信服务（YomkService 子类，/YomkDdsHandler 服务名；逐端点渐进登记）
│   │   └── py.typed
│   └── url/dds/                # URL 常量池子包（并入框架 yomk.url 常量池，与 yomk/url/ctx 同构）
│       ├── __init__.py             #   GET_VERSION/CREATE_NODE 端点常量（注明功能作用与统一请求形态）
│       ├── __init__.pyi            #   端点常量类型桩
│       └── py.typed
├── cmake/                      # CMake 模块
│   └── YomkServerPyVersionCheck.cmake  # 框架版本下限校验
├── docs/                       # 权威文档库（双册制：功能文档 features/ + 用户使用手册 manual/，入口 docs/README.md）
├── examples/                   # 可执行示例（随库装入 <前缀>/bin，运行方式见各文件头注释）
│   ├── example_yomk_dds_topic.py / example_yomk_dds_topic_loan.py   # 同进程闭环 / loan 判空回退对照
│   ├── example_yomk_dds_pub.py / example_yomk_dds_sub.py            # 最小发布端 / 订阅端（跨进程配对）
│   ├── example_ros2_interop_pub.py / example_ros2_interop_sub.py    # ROS2 互通两端
│   └── example_discover_server_pub.py / example_discover_server_sub.py  # 发现服务器直配两端（域 100/200 跨域）
├── test/run_tests.sh           # 全量测试运行器（与 YomkServerPy run_tests.sh 同构，登记清单见 TESTS 数组）
├── test/run_ros2_interop.sh    # ROS2 真机互通手动回归脚本（常规回归树不含，需 ROS2 环境）
├── test/yomk_dds_handler/      # 核心通信服务层测试（共 10 项：契约/生命周期/主题/类型/loan/改名互通/并发/压力）
│   ├── test_yomk_dds_handler_contract.py   #   服务守卫链 + env 缺省矩阵 + 内省（DDS-free）
│   ├── test_yomk_dds_node_lifecycle.py     #   建点/回滚/teardown/直配/XML/spawn 连通（真 DDS）
│   └── test_yomk_dds_topic.py              #   主题端点注册守卫/端到端/类型冲突/QoS 匹配读回（真 DDS）
├── test/fastdds/               # fastdds 绑定基础测试
│   └── test_fastdds.py             #   发布者/订阅者互通（msg 类型）+ 安装树导入来源校验
├── test/ros2_interop/          # ROS2 真机互通判定程序（run_ros2_interop.sh 消费）
├── thirdparty/                 # 第三方预编译安装树（随库安装）
│   ├── Fast-DDS-3.6.1/install      #   Fast-DDS C++ 库（libfastdds/libfastcdr 等动态库）
│   ├── Fast-DDS-python-2.6.1/install #   fastdds Python 绑定模块（SWIG，落 site-packages/fastdds）
│   └── Fast-DDS-Gen-4.3.0          #   IDL 代码生成器（运行需 java 17）
├── idl/                        # IDL 源文件目录（只存 .idl，生成源码不入库，build_ubuntu.sh 经 yomkdds_build_idl.sh 直编）
│   └── std_msgs.idl                #   消息类型定义（module yomk/dds_idl/std_msgs，全部 M* 类型）
├── CMakeLists.txt              # 安装规则 + 版本注入（单一来源 project(VERSION)）+ 命名空间守卫 + 框架就位校验
├── build_ubuntu.sh             # 一键安装脚本（参考 YomkServerPy，交互输入安装前缀）
├── scripts/
│   ├── yomkdds_build_idl.sh    # IDL 类型一键 生成/编译/安装（loan 支持，随库装入 <前缀>/bin，装 yomk/dds_idl/ 类型域）
│   └── yomkdds_launch_discover_server.sh  # 发现服务器启动脚本（UDP/TCP，随库装入 <前缀>/bin）
└── README.md
```

## 命名空间纪律（必须遵守）

框架的 `yomk/`、`yomk/msgs/`、`yomk/url/` 三层是 **PEP 420 命名空间包**（无 `__init__.py`，
`import yomk` 不加载任何子模块、`yomk.__file__ is None`）。本扩展依赖
该机制与框架合并，因此：

- 扩展仓库**不得创建** `yomk/__init__.py`、`yomk/msgs/__init__.py` 或 `yomk/url/__init__.py`
  （CMakeLists.txt configure 期做守卫检查，命中即 FATAL_ERROR）；
- 只新增自己的叶子目录（本扩展为 `yomk/msgs/dds/`、`yomk/dds/` 与 `yomk/url/dds/`）；
- 扩展域版本与框架同构：CMake 构建期注入 `_version.py`，
  `__init__.py` 以 `try: from ._version import __version__ except ImportError` 兜底。

## 扩展运行时服务纪律

框架只拉起 5 个内置服务，**不做隐式发现**。扩展服务由使用方显式注册：

```python
from yomk.server import server
from yomk.dds import YomkDdsHandler

server().async_thread(1).init()
server().srv(YomkDdsHandler).create()   # 显式注册后 /YomkDdsHandler/* 才可达
```

## 安装与验证

安装须与 YomkServerPy 同前缀（扩展按 PEP 420 并入框架 site-packages/yomk/）：

```bash
./build_ubuntu.sh      # 一键安装（默认取 YOMK_PREFIX_PATH；依赖 cmake/python3/g++/swig/python3-dev）
./test/run_tests.sh    # 全量测试（缺省消费 $YOMK_PREFIX_PATH 安装树，--prefix 可覆盖）
```

或手动 CMake：

```bash
cmake -S . -B build -DCMAKE_INSTALL_PREFIX=/opt/yomk
sudo cmake --install build   # 安装期校验框架就位（安装后冒烟：python3 -c "import fastdds, yomk.dds"，普通用户身份）
```

安装后可用：

```python
from yomk.dds import YomkDdsHandler, dds            # 核心通信服务 + dds 域 builder
from yomk.url.dds import GET_VERSION, CREATE_NODE   # 扩展 URL 常量（并入框架 yomk.url 常量池）

server().url(GET_VERSION).msg(None).request()       # 统一请求形态
dds().version()   # dds 版本查询终结，返回 Response（data 为 "YomkDds v<版本>" 字符串）
```

### 创建节点（builder 链 / 统一请求两形态）

```python
from yomk.msgs.dds import CreateNodeRequest

# 形态一：builder 链式（未传入的项由请求构造期读环境变量缺省，见下）
dds().node("my_node").domain(0).udp_ds("192.168.10.5:11811").create()
dds().node("my_node").domain(0) \
     .udp_ds("192.168.10.5;192.168.10.6:11812") \
     .tcp_ds("192.168.20.5:12100").create()

# 形态二：统一请求（CreateNodeRequest：node_name 唯一非空、domain_id [0,232]、
# udp/tcp_discover_server_locator 直配聚合串 "ip[:port];ip[:port]"（端口缺省
# 11811），空串 = 不直配）
server().url(CREATE_NODE).msg(CreateNodeRequest(node_name="my_node", domain_id=0)).request()

# env 自动直配：总开关开（YOMKDDS_USE_DISCOVER_SERVER=true）时未传入的直配项
# 读 YOMKDDS_UDP_DISCOVER_SERVERS / YOMKDDS_TCP_DISCOVER_SERVERS 原值；
# 域号缺省读 YOMKDDS_DDS_DOMAIN_ID（未设置/非法/越界回落 0）
dds().node("my_node").create()

# 删除节点（与 create() 构销对；teardown 释放参与者与全部关联实体，
# 删除后节点名可复用）
dds().node("my_node").remove()

# 注册发布主题（类型注册 + topic 建/复用 + writer 登记；注册后即可发布）
from yomk.msgs.dds import DDSQosProfile
import yomk.dds_idl.std_msgs as YomkDdsStd   # idl/std_msgs.idl 生成的类型模块

dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()).create_pub()

# QoS：全哨兵缺省 = 保持 Fast DDS 底座；非哨兵项逐项覆盖。
# ROS2 兼容底座三档：ros2_default_publisher()（KEEP_LAST(10)+RELIABLE+VOLATILE+
# AUTOMATIC）、ros2_default_subscriber()（BEST_EFFORT 版）、ros2_sensor_data()
# （KEEP_LAST(5)+BEST_EFFORT 版）
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .qos(DDSQosProfile.ros2_default_publisher()).create_pub()

# 注册订阅主题（逐条回调；callback 必填，消息实例仅回调期间有效——
# 复用接收缓冲，下一条到达即覆盖）
dds().node("my_node").topic("chatter").type(YomkDdsStd.MStringPubSubType()) \
     .sub_cb(lambda msg: print(msg.data())).create_sub()

# 发布一条消息（data 借用语义：同步写入，caller 保留并自行管理其生命周期；
# 主题须先经 create_pub_topic 注册）
msg = YomkDdsStd.MString()
msg.data("hello")
dds().node("my_node").topic("chatter").data(msg).publish()

# 借出发布缓冲（唯一非 Response 终结——返回样本判空即失败判定；绑定
# Fast-DDS-python 2.6.1 未暴露可用借出通道，loan() 恒返回 None，业务
# 以判空分支回退普通发布路径）
sample = dds().node("my_node").topic("chatter").loan()
if sample is None:
    # 借出失败：回退普通发布路径
    msg = YomkDdsStd.MString()
    msg.data("hello")
    dds().node("my_node").topic("chatter").data(msg).publish()

# 归还未发布的借出缓冲（Response 终结——归还成功后样本指针即失效，
# 不得再访问；已发布的样本不经此归还，发布即交回中间件。绑定缺归还
# 通道时恒失败，借出恒失败场景下业务无样本可归还，判空分支已覆盖）
dds().node("my_node").topic("chatter").sample(sample).return_loan()
```

dds 域 builder 与框架各域同构，遵循三条 API 形态纪律：

1. **builder 是模块自己的 API**——只封装本模块自有接口（当前有版本查询终结
   `dds().version()`、XML profiles 加载 `dds().load_cfg()` / `dds().xml(path)
   .load_cfg()`、节点创建链 `dds().node(name).domain(d).udp_ds(loc)
   .tcp_ds(loc).create()`、删除 `dds().node(name).remove()`、发布主题注册
   `dds().node(name).topic(t).type(tp).qos(q).create_pub()`、订阅主题注册
   `dds().node(name).topic(t).type(tp).qos(q).sub_cb(cb).create_sub()`、
   消息发布 `dds().node(name).topic(t).data(d).publish()`、借出发布缓冲
   `dds().node(name).topic(t).loan()`（唯一非 Response 终结）与缓冲归还
   `dds().node(name).topic(t)[.sample(s)].return_loan()`），
   不重复框架通用请求链路；新增业务终结
   方法时在 `yomk/dds/builder.py` 按同风格追加。
2. **builder 可省略**（可选件）：不提供时须在运行时域 `__init__` 或 URL 常量池
   注释中写明统一请求调用形态并说明各 URL 常量的功能作用。
3. **推荐优先使用统一请求接口**（框架封装好的统一请求形态，屏蔽 URL 之下的路由细节）：

```python
server().url(GET_VERSION).msg(None).request()
```

## 第三方依赖（随库安装）

Python-only 用户无需自行部署 Fast-DDS 运行时，依赖由本扩展自行随库安装
（`thirdparty/` 预编译安装树经 CMake `install(DIRECTORY ...)` 落入
同一前缀）：`fastdds` 绑定模块落 `lib/pythonX.Y/site-packages/fastdds`，
`libfastdds`/`libfastcdr` 等动态库落 `lib/`，`build_ubuntu.sh` 幂等注册 ldconfig
（`/etc/ld.so.conf.d/yomk.conf`）解析绑定模块的动态库依赖（无 RPATH）。
安装后任意终端可直接 `import fastdds`。

## IDL 通信数据包安装（yomkdds_build_idl.sh）

将自定义 IDL 一键生成/编译/安装为可 import 的消息类型工程（支持 loan）。
随库装入 `<前缀>/bin/yomkdds_build_idl`（install(PROGRAMS)），安装后任意终端
可直接调起；源码树内调试用 `bash scripts/yomkdds_build_idl.sh ...`（下同）。
依赖：cmake/python3/g++/swig/python3-dev/java 17（fastddsgen 运行时）；
生成工具**仅使用安装树内的 fastddsgen**（`$YOMK_PREFIX_PATH/scripts/fastddsgen`），
不使用源码 `thirdparty/` 中的：

```bash
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl                       # 交互输入安装路径
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl -p /opt/yomk          # 推荐：-p 指定（可 tab 补全）
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl -p /opt/yomk -d build_idl/std_msgs
# -d 固定生成目录（复用增量编译，目录不存在则创建，父目录须已存在）；
# 交互输入时若前缀父目录不存在会判定为疑似拼写错误并拒绝；调试输入链路:
# INSTALL_IDL_DEBUG=1 bash scripts/yomkdds_build_idl.sh ...
```

流程与产物：

1. **生成**：`<生成目录>`（`-d` 指定，固定目录复用；缺省当前目录
   `./build_idl_<YYYYMMDD_HHMMSS>/`，均被 .gitignore 的 `build*/` 规则忽略）下生成类型工程
   （`fastddsgen -python -d . -de final <idl>`，`-de final` 即 loan 支持）；
   复用目录时以 `.idl_sha` 快照比对——IDL 未变跳过重新生成、保留产物原 mtime，
   后续 `cmake --build` 增量秒级完成（避免 SWIG 大文件全量重编）；
   工程可重复编译，留作源码归档或删除均可
2. **编译**：生成目录内 cmake 配置/编译；自定义前缀无 Fast-DDS 安装树时，
   依赖解析自动回退框架前缀（`$YOMK_PREFIX_PATH`）
3. **安装 + 校正**：C++ 类型库落 `<前缀>/lib/`、C++ 头文件（`<IDL文件名>.hpp` /
   `<IDL文件名>PubSubTypes.hpp`）落 `<前缀>/include/yomk/dds_idl/`（与 IDL namespace yomk::dds_idl 对应；ldconfig 刷新，免密 sudo 可用
   则自动执行）；Python 模块自动校正 Debian `posix_local` scheme 的
   `local/.../dist-packages` 偏移，目的地按前缀分派：

| 安装前缀 | Python 模块落点 | 导入形态 |
| --- | --- | --- |
| 默认（`$YOMK_PREFIX_PATH`，与框架同前缀） | `<前缀>/lib/pythonX.Y/site-packages/yomk/dds_idl/` | `yomk.dds_idl.<IDL文件名>`（类型域，与服务域 yomk/dds 并列） |
| 自定义前缀 | `<前缀>/lib/pythonX.Y/site-packages/yomk/dds_idl/`（同上） | 同上 |

### 命名空间设计（重要，先读这段再写 IDL）

**Python 模块名只由 IDL 文件名决定，IDL 里声明的 module 链不体现在 Python 侧。**

以 `idl/std_msgs.idl`（`module yomk { module dds_idl { module std_msgs { struct MString ... } } }`）为例：

| 消费侧 | 命名空间形态 |
| --- | --- |
| C++（生成的头文件/库） | 完整保留 module 层级：`namespace yomk::dds_idl::std_msgs`，`#include <yomk/dds_idl/std_msgs.hpp>` |
| Python（安装后的模块） | 只剩文件名一层：`from yomk.dds_idl.std_msgs import MString` |

**为什么这样设计**：安装目的地 `yomk/dds_idl/` 本身已经表达了类型域层级（与 IDL module 链 `yomk/dds_idl` 对应）；若再把
IDL 的 module 链叠加为目录层级，会得到 `yomk/dds_idl/yomk/dds_idl/std_msgs/std_msgs`
这样的多层嵌套（实际踩过的坑）。且 SWIG 生成的 Python 代理本来就是扁平的——
module 声明在 Python 侧从来不产生类的命名空间，只产生目录嵌套，保留它徒增层级。

由此两条使用约束：

1. **IDL 文件名必须全局唯一**：Python 模块目录按文件名落位，且安装时覆盖
   同名目录——两个 module 链不同但文件名相同的 IDL，后装的覆盖先装的
2. **不要指望用 module 声明做 Python 侧的业务分层**：想按业务拆分模块，就
   拆成多个 `.idl` 文件（每个文件 = `yomk/dds_idl/` 下一个模块）

安装脚本会自动完成上述剥离/合并（含 module 链与扩展域同名的父目录、剩余
module 层与文件名工程目录同名如 `std_msgs/std_msgs` 的情况），用户无需关心
module 声明怎么写——**最终一律单层落在 `yomk/dds_idl/<IDL文件名>/`**。

脚本收尾会打印本次实际的落点与导入形态（无需自行推导）。

**自定义前缀注意**：该前缀若仅含 msg 模块（未用 `build_ubuntu.sh` 完整部署扩展域），
与框架同时挂载时，框架侧的 `yomk.dds` 常规包（PEP 420）会遮蔽本前缀的
`yomk/dds_idl` 命名空间段，无法以 `yomk.dds_idl.<模块>` 导入——需向该前缀完整部署
扩展域，并将其 site-packages 挂在框架之前；脚本验证会检测此情况并降级为
"直挂 `yomk/dds` 校验模块文件"同时给出警告。

   自定义前缀不在系统 PYTHONPATH 内，使用前需自行挂载（且须挂在框架
   site-packages 之前，避免框架侧 `yomk.dds` 常规包遮蔽，见上方注意）：

```bash
export PYTHONPATH=<自定义前缀>/lib/pythonX.Y/site-packages:$PYTHONPATH
```

脚本收尾打印实际落点与导入形态，并做导入冒烟（通过才 exit 0）。

## 新增一个 IDL 消息库的标准流程

```bash
# 1. 编写 .idl 放入 idl/ 目录（module 声明层级随意，安装时会自动剥离/合并）
$EDITOR idl/<新名称>.idl

# 2. 编译安装（二选一）
bash scripts/yomkdds_build_idl.sh idl/<新名称>.idl -p /opt/yomk    # 单独安装该 IDL（推荐）
./build_ubuntu.sh                                          # 或全量重建（对 idl/*.idl 逐个执行）

# 3. 使用（导入形态 yomk.dds_idl.<文件名>，类型字段走 getter/setter）
python3 -c "from yomk.dds_idl.<新名称> import <类型名>"
```

安装后即可用生成的类型收发数据（示例，以 `idl/std_msgs.idl` 的实测为准）：

```python
from yomk.dds_idl.std_msgs import MString

data = MString()
data.data("hello")    # 字段写入走 setter
data.data()           # 字段读取走 getter，返回 'hello'
```

## 版本号管理

版本机制与 YomkServerPy 完全同构，编译期注入的单一来源链：
`CMakeLists.txt` 的 `project(YomkDds VERSION x.y.z)` → `YOMK_DDS_VERSION` →
`configure_file` 生成 `yomk/dds/_version.py` → `yomk.dds.__version__`
（`YomkDdsHandler` 的 `/get_version` 端点暴露）。改版本 = 改 [CMakeLists.txt:8](CMakeLists.txt#L8)
的 `project(VERSION)` 一行，重跑 `./build_ubuntu.sh` 即生效；
源树直用（未经安装注入）时 `__version__` 回退 `"unknown"`（与框架各域一致）。

## 功能端点

核心通信服务 `/YomkDdsHandler`（9 端点，逐端点渐进登记）：

| 端点 | URL 常量 | 请求包 | 回包 |
| --- | --- | --- | --- |
| 版本查询 | `GET_VERSION` (`/YomkDdsHandler/get_version`) | 无（msg 可省略，忽略载荷） | `Response.data` 为 `"YomkDds v<版本>"` 字符串 |
| XML profiles 加载 | `LOAD_CFG` (`/YomkDdsHandler/load_cfg`) | `LoadCfgRequest`：xml_path（文件路径，相对/绝对均可）；`dds().load_cfg()` 缺省路径 None 构造期经总开关 `YOMKDDS_USE_XML_PROFILE` 门控读 `YOMKDDS_XML_PROFILE_PATH`，`dds().xml(path).load_cfg()` 显式路径直用不读 env | 成功 `msg` 为 `"ok"`（缓存 raw 串，再次成功整体替换）；失败逐因回显（路径空/文件不可读/文件为空/`load_XML_profiles_file` 失败 rc 整值回显） |
| 创建节点 | `CREATE_NODE` (`/YomkDdsHandler/create_node`) | `CreateNodeRequest`：node_name（唯一节点名，非空）、domain_id（[0,232]）、udp/tcp_discover_server_locator（直配聚合串，空串=不直配，未传项经环境变量缺省） | 成功 `msg` 为 `"ok"`，`data` 无负载；失败逐因回显（节点名空/域号越界/节点重名/建点失败原因） |
| 删除节点 | `DELETE_NODE` (`/YomkDdsHandler/delete_node`) | 框架 `String` 包：value（待删除节点名）；`dds().node(name).remove()` 链式直发 | 成功 `msg` 为 `"ok"`（teardown 释放 + 登记移除，删除后节点名可复用）；失败逐因回显（节点不存在） |
| 注册发布主题 | `CREATE_PUB_TOPIC` (`/YomkDdsHandler/create_pub_topic`) | `CreatePubTopicRequest`：node_name、topic_name、type（消息类型实例 `XxxPubSubType()`，caller 构造）、qos（`DDSQosProfile`，全哨兵默认保持 Fast DDS 底座，ROS2 底座用 `DDSQosProfile.ros2_default_publisher()`）；`dds().node(name).topic(t).type(tp).create_pub()` 链式直发 | 成功 `msg` 为 `"ok"`（类型注册 + topic 建/复用 + writer 登记表）；失败逐因回显（节点不存在/注册失败：未累积 type/主题重名/QoS 非法组合） |
| 注册订阅主题 | `CREATE_SUB_TOPIC` (`/YomkDdsHandler/create_sub_topic`) | `CreateSubTopicRequest`：node_name、topic_name、type（消息类型实例）、callback（每收到一条消息回调一次；消息实例仅回调期间有效）、qos（`DDSQosProfile`，全哨兵默认保持 Fast DDS 底座）；`dds().node(name).topic(t).type(tp).qos(q).sub_cb(cb).create_sub()` 链式直发，callback 必填 | 成功 `msg` 为 `"ok"`（类型注册 + topic 建/复用 + reader/回调登记）；失败逐因回显（节点不存在/注册失败：未累积 type/未累积 callback（builder 侧 Invalid 拦截）/主题重名/QoS 非法组合） |
| 发布消息 | `PUBLISH` (`/YomkDdsHandler/publish`) | `PublishRequest`：node_name、topic_name（已注册发布主题名）、data（消息实例，借用语义：同步写入，caller 保留并自行管理其生命周期）；`dds().node(name).topic(t).data(d).publish()` 链式直发 | 成功 `msg` 为 `"ok"`（同步写入经中间件序列化路径）；失败逐因回显（节点不存在/发布失败：主题未注册/数据空） |
| 借出发布缓冲 | `LOAN` (`/YomkDdsHandler/loan`) | `LoanRequest`：node_name、topic_name；`dds().node(name).topic(t).loan()` 链式直发（唯一非 Response 终结，返回样本判空即失败判定） | 成功 `Response.data` 为 `LoanSample` 包（sample 经 /publish 发布或 /return_loan 归还）；失败 `msg` 逐因回显（节点不存在/借出失败：主题未注册）。差异告知：绑定 Fast-DDS-python 2.6.1 未暴露可用借出通道（`DataWriter.loan_sample` 的 void*& 出参在 Python 侧无可写引用类型，`discard_loan` 未暴露），loan() 恒返回 None——业务以判空分支回退普通发布路径 |
| 归还借出缓冲 | `RETURN_LOAN` (`/YomkDdsHandler/return_loan`) | `ReturnLoanRequest`：node_name、topic_name（已注册发布主题名）、sample（/loan 借出的样本）；`dds().node(name).topic(t)[.sample(s)].return_loan()` 链式直发（未累积 sample 无 builder 侧拦截，节点层失败） | 成功 `msg` 为 `"ok"`（样本交回 writer 池，指针即失效）；失败 `msg` 逐因回显（节点不存在/归还失败：主题未注册/样本空）。差异告知：绑定 Fast-DDS-python 2.6.1 未暴露 `discard_loan`，return_loan() 恒失败回显失败原因——借出恒失败场景下业务无样本可归还，判空分支已覆盖；已发布的样本不经此归还（发布即交回中间件） |

节点直配差异告知：UDP discovery server 直配完整可用（发现与收发）；TCP 直配
照推 TCPv4 locator——建点成功，但实际连通需 XML profiles 提供 TCPv4 传输
（经 `load_cfg` 端点装载后生效，见 [xml-profiles 配置](docs/features/xml-profiles.md)）
或绑定侧提供 TCPv4 传输描述符。未直配时经组播自动发现（同域可达）。

XML profiles 配置：`load_cfg` 完成文件解析校验与 raw 串缓存（再次成功调用整体
替换缓存）；建点时按 XML QoS 三级提取链（按节点名 profile → 默认档兜底 → 全落空
重置 DEFAULT 底座）对新建节点打底，与直配的叠加优先级为直配 > XML > 默认。
`load_cfg` 须在建点前调用；详见 [XML profiles 配置](docs/features/xml-profiles.md)。
