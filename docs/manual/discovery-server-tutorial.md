# 使用手册：发现服务器与跨域互通教程

> **本文档覆盖范围**：用随库脚本启动发现服务器，并用环境变量直配跑通跨域（域 100 ↔ 域 200）收发全流程；含显式直配（代码传参）与 TCP 直配的差异说明。机制契约见 [../features/discovery-server.md](../features/discovery-server.md)；环境变量速查见 [env-vars-reference.md](./env-vars-reference.md)。

## 目标

完成本文档后，你将：

1. 用 `yomkdds_launch_discover_server.sh` 启动一个发现服务器（UDP）；
2. 用环境变量让两个不同域号的进程经 server 互通（随库示例对跑）；
3. 知道 TCP 直配当前的能力边界与补救路径。

## 前提与准备

- YomkDds 已安装（[setup-and-build.md](./setup-and-build.md)）；
- 同机演示三终端即可；跨机演示把 server 起在可达 IP 上（`--ip` 指定监听地址），client 直配串写该 IP；
- DS 模式下 server 不校验域号——这是跨域互通的机制基础。

## 分步操作

### 第 1 步：启动发现服务器

```bash
# 终端 1：UDP server，监听 127.0.0.1:11811（缺省随 --type）
bash scripts/yomkdds_launch_discover_server.sh
# 可选参数：
#   --ip 127.0.0.1     监听地址（缺省 127.0.0.1）
#   --port 11811       监听端口（缺省随 --type：udp→11811，tcp→42100）
#   --type udp|tcp     监听协议（缺省 udp）
```

脚本前台运行，Ctrl+C 停止；server id 固定 `-i 0`。二进制定位按序探测安装树中的 `fast-discovery-server` 工具（安装产物缺执行位时拷贝到临时目录补执行位运行，退出自动清理）。

### 第 2 步：设置直配环境变量并运行订阅端（域 200）

```bash
# 终端 2
export YOMKDDS_USE_DISCOVER_SERVER=true
export YOMKDDS_UDP_DISCOVER_SERVERS=127.0.0.1:11811    # 须与 server 一致
python3 examples/example_discover_server_sub.py
```

订阅端节点域号显式 200，直配串取 env（`node().create()` 缺省形态）。

### 第 3 步：运行发布端（域 100）

```bash
# 终端 3
export YOMKDDS_USE_DISCOVER_SERVER=true
export YOMKDDS_UDP_DISCOVER_SERVERS=127.0.0.1:11811
python3 examples/example_discover_server_pub.py
```

发布端节点域号显式 100——与订阅端不同域，但在 DS 模式下互通。

### 第 4 步：观察跨域收流

订阅端逐条打印 `[RECV]`，Ctrl+C 退出时打印总收条数（实测跨域 100/200 收 12 条 failed=0）。Ctrl+C 退出并清理两端节点。

### 第 5 步（可选）：显式直配（代码传参形态）

不想用环境变量时，在节点创建链上显式传入：

```python
dds().node("my_node").domain(0) \
     .udp_ds("192.168.10.5:11811").create()       # 显式直配直用不读 env
```

显式传参直用；均不传才走 env 缺省（总开关门控）。

## 预期输出

```
# 终端 1（server：打印监听协议/地址/端口与 client 等价直配串提示）
# Fast DDS Discovery Server 监听 127.0.0.1:11811

# 终端 2（订阅端，域 200）
[ExampleDiscoverServerSub] [RECV] hello world 0
...
# Ctrl+C 退出：[ExampleDiscoverServerSub] received total=N messages

# 终端 3（发布端，域 100）
[ExampleDiscoverServerPub] [SEND] hello world 0
...
# Ctrl+C 退出：[ExampleDiscoverServerPub] publish done: total=N failed=M
```

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| 完全收不到（走多播） | 忘了 `export YOMKDDS_USE_DISCOVER_SERVER=true`——总开关关闭时 env 直配串被忽略，跨域场景将静默不互通 |
| server 起来了但 client 连不上 | 直配串 IP:port 与 server 监听不一致；`127.0.0.1` 仅本机可达，跨机用真实 IP |
| `create node failed: ... invalid port in serverLocator item [...]` | 直配串格式非法（四类逐字错误串之一）——格式 `"ip[:port];ip[:port]"`，port 1..65535 |
| TCP 直配建点成功但不通 | 当前绑定缺 TCPv4 传输描述符——照推 locator 建点成功，实际连通需 XML profiles 提供 TCPv4 传输（`transport_descriptor type="TCPv4"`，经 [xml-profiles-tutorial.md](./xml-profiles-tutorial.md) 装载） |
| 同域多机无 server 也通 | 同域同网段本就经组播互通——DS 用于多播受限/跨网段/跨域场景 |
| client 端口没写 | 直配串可省略端口（缺省 11811）；server 用非缺省端口时必须显式写 |

## 延伸阅读

- 直配契约与叠加优先级：[../features/discovery-server.md](../features/discovery-server.md)
- XML 提供 TCPv4 传输与 discoveryServersList 打底：[xml-profiles-tutorial.md](./xml-profiles-tutorial.md)

返回[手册入口](./README.md)。
