# 使用手册：环境搭建与编译安装

> **本文档覆盖范围**：安装依赖检测、`build_ubuntu.sh` 一键编译安装、第三方依赖随库安装机制（Fast-DDS / fastdds Python 绑定）、安装后验证与全量测试。安装后的第一步使用见 [quick-start.md](./quick-start.md)；自定义 IDL 类型安装见 [idl-type-install.md](./idl-type-install.md)。

## 目标

完成本文档后，你将：

1. 在与 YomkServerPy 相同前缀下安装好 YomkDds 扩展（PEP 420 命名空间并入 `site-packages/yomk/`）；
2. 任意终端可直接 `import fastdds`、`from yomk.dds import dds`；
3. 跑通全量测试确认安装健康。

## 前提与准备

- Ubuntu 22.04（或同构发行版）、Python ≥ 3.10、YomkServerPy 已安装且 `YOMK_PREFIX_PATH`/`PYTHONPATH` 已由框架 `build_ubuntu.sh` 配置；
- 构建依赖：`cmake`、`python3`、`g++`、`swig`（4.0.x，Ubuntu noble 执行名可能为 `swig4.1`）、`python3-dev`（Python.h）；IDL 类型工程额外依赖 `java 17`（fastddsgen 运行时，见 [idl-type-install.md](./idl-type-install.md)）；
- 安装须与 YomkServerPy **同前缀**（扩展按 PEP 420 并入框架 `site-packages/yomk/`，不同前缀无法与框架子包合并）。

## 分步操作

### 第 1 步：一键安装

```bash
cd YomkDdsPython
./build_ubuntu.sh
```

脚本行为（逐段）：

1. **依赖检查**：依次探测 `cmake` / `python3` / `g++` / `swig` / `python3-dev`，缺失即报错退出（给出 apt 安装提示）；
2. **交互输入安装路径**：回车取缺省 `$YOMK_PREFIX_PATH`（框架安装前缀）；
3. **CMake 配置 + 安装**：纯 Python 扩展无编译产物，CMake 仅负责版本注入（`CMakeLists.txt` 的 `project(VERSION)` → configure 生成 `yomk/dds/_version.py`）与落盘安装；安装期校验框架就位（纯文件检查，命名空间守卫于 configure 期）；
4. **编译安装 msg 类型库**：经 `scripts/yomkdds_build_idl.sh` 从 `idl/*.idl` 逐个生成/编译/安装（含 `std_msgs`）；
5. **第三方随库安装**：`thirdparty/` 预编译安装树经 `install(DIRECTORY ...)` 落入同一前缀——`fastdds` 绑定模块落 `lib/pythonX.Y/site-packages/fastdds`，`libfastdds`/`libfastcdr` 等动态库落 `lib/`；
6. **ldconfig 注册**：`fastdds` 绑定模块无 RPATH，动态库依赖经 `/etc/ld.so.conf.d/yomk.conf` + `ldconfig` 解析；
7. **import 冒烟**：以调用者身份执行导入验证（sudo 安装时 root 看不见 user-site 的 pip 依赖，故冒烟不放 install(CODE)）。

或手动 CMake（等价路径）：

```bash
cmake -S . -B build -DCMAKE_INSTALL_PREFIX=/opt/yomk
sudo cmake --install build
```

### 第 2 步：验证安装

```bash
# 1. 绑定模块可用（任意终端）
python3 -c "import fastdds; print('fastdds ok')"

# 2. 扩展域可用 + 版本注入正常
python3 -c "from yomk.dds import dds, __version__; print(__version__)"

# 3. IDL 类型域可用
python3 -c "from yomk.dds_idl.std_msgs import MString; print('std_msgs ok')"
```

`import` 冒烟直接以普通用户身份运行安装后的导入链即可（与 build_ubuntu.sh 第 7 段等价）：

```bash
python3 -c "import fastdds, yomk.dds"   # 无异常即导入链健康
```

### 第 3 步：全量测试（可选，验证健康）

```bash
./test/run_tests.sh    # 缺省消费 $YOMK_PREFIX_PATH 安装树，--prefix 可覆盖
```

测试分类按模块重组（`test/yomk_dds_handler/` 契约与生命周期、`test/fastdds/` 绑定基础），日志落 `test/test_logs/<时间戳>/`。ROS2 真机互通回归（需 ROS2 环境）单独运行：`./test/run_ros2_interop.sh`（常规回归树不含）。

## 预期输出

- `./build_ubuntu.sh` 依次输出：`-- 依赖检查通过: cmake, python3, g++, swig, python3-dev` → `-- 安装路径: <前缀>` → CMake 安装 → `-- 刷新动态库缓存 (ldconfig)...` → import 冒烟通过（exit 0）；
- 第 2 步三条 python 命令分别打印 `fastdds ok`、版本号（如 `0.2.21`）与 `std_msgs ok`；
- `./test/run_tests.sh` 各用例逐行 `[PASS]` 并汇总 `YomkDds 扩展全量测试通过: 11/11`，退出码 0。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| `缺少依赖: swig` | `sudo apt install swig`（需 4.0.x；Ubuntu noble 可执行名 `swig4.1` 亦可） |
| `缺少依赖: python3-dev` | `sudo apt install python3-dev`（SWIG 绑定编译需要 Python.h） |
| import `fastdds` 报动态库缺失 | 绑定模块无 RPATH，确认 `/etc/ld.so.conf.d/yomk.conf` 已注册并执行过 `sudo ldconfig`（`build_ubuntu.sh` 幂等注册） |
| import `yomk.dds` 失败 | 确认与 YomkServerPy 同前缀安装、框架 `build_ubuntu.sh` 已先执行（`YOMK_PREFIX_PATH`/`PYTHONPATH` 就位） |
| 安装期框架就位校验失败 | 扩展未检测到框架 `yomk` 命名空间包——先安装框架或核对前缀 |
| 自定义 IDL 前缀与框架同时挂载时 `yomk.dds_idl` 无法导入 | 框架侧 `yomk.dds` 常规包遮蔽命名空间段——须完整部署扩展域并挂在框架 site-packages 之前（详见 [idl-type-install.md](./idl-type-install.md)） |

## 延伸阅读

- 安装自定义 IDL 类型：[idl-type-install.md](./idl-type-install.md)
- 第一个发布订阅程序：[quick-start.md](./quick-start.md)
- 版本号管理机制（单一来源链）：仓库根 `README.md`「版本号管理」节

返回[手册入口](./README.md)。
