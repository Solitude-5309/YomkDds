# 使用手册：第三方库从源码重建（thirdparty）

> **本文档覆盖范围**：用 `scripts/build_fastdds_3.6.1.sh` 从 eProsima 官方发布压缩包重建 `thirdparty/` 下的 Fast DDS 三件套（C++ 库、Python 绑定、Gen 代码生成器），支持指定 GCC 版本编译，编译产物按 GCC 版本分代存放于 `<o>/gcc-<N>/`。适用于需要换编译器版本重编第三方库、离线重建、或升级第三方版本的场景。YomkDds 自身的编译安装不在本文档范围（见 [setup-and-build.md](./setup-and-build.md)）。

## 目标

按本文档操作完后，你将得到：

1. 一棵由指定 GCC 版本从源码编译出的 `thirdparty` 风格输出树（`<输出根>/gcc-<N>/Fast-DDS-<版本>/install/` 等，Gen 单份），与仓库 `thirdparty/` 同构，可直接整体替换；
2. 一套可复用的源码工作区：官方发布压缩包保留在源码目录，脚本按需解压同名目录，重跑幂等；
3. 三个组件全部通过脚本自检：C++ 库、Python 绑定、fastddsgen。

## 前提与准备

| 依赖 | 要求 | 说明 |
|---|---|---|
| 源码压缩包 | eProsima 官方发布 `*.tar.gz`，放入源码目录（默认 `tmp/source_code`） | 需要 6 个：`Fast-DDS-<v>`、`Fast-CDR-<v>`、`foonathan_memory_vendor-<v>`、`Fast-DDS-python-<v>`、`Fast-DDS-Gen-<v>`、`IDL-Parser-<v>`（gen 的子模块依赖）；压缩包名与解压目录名必须一致（官方包天然满足） |
| gcc-N / g++-N 或 clang-N / clang++-N | `--gcc` / `--clang` 指定的版本 | 缺失时脚本自动 apt 安装；Ubuntu 22.04 默认源 gcc 只有 9/10/11/12（13 需 xPack 工具链或 PPA），clang 11-15 齐备 |
| 系统库 | libasio-dev、libtinyxml2-dev、libssl-dev | 脚本按头文件探测（`/usr/include/asio.hpp` 等），缺失时自动 apt 补齐 |
| swig | 4.0.x（< 4.2） | Python 绑定编译依赖（22.04 的 swig 即 4.0.2） |
| python3-dev | 与系统 Python 匹配 | Python 绑定编译依赖 |
| Java | 17 及以上 | 仅 Fast-DDS-Gen 的 gradle 构建需要；首次构建会联网下载 gradle 发行版与依赖 |
| CMake | ≥ 3.24（Fast-DDS-python 要求） | 本仓库环境实测 cmake 4.x 可用 |

不需要预装 YomkServer，`YOMK_PREFIX_PATH` 与本文档无关。

## 分步操作

### 第 1 步：放置压缩包

把官方发布压缩包放入源码目录（路径可自定义，下文以默认值为例）：

```bash
mkdir -p tmp/source_code
cp Fast-DDS-3.6.1.tar.gz tmp/source_code/
# 其余 5 个压缩包同理
```

版本号从压缩包文件名**自动探测**，无需改脚本：

- 同名前缀多版本并存时取版本号最高者（如同时有 `Fast-DDS-3.5.1` 与 `Fast-DDS-3.6.1` 则编 3.6.1）；
- 匹配规则以数字锚定版本段，`Fast-DDS-*` 不会误匹配 `Fast-DDS-python-*` / `Fast-DDS-Gen-*`。

### 第 2 步：运行重建脚本

```bash
./scripts/build_fastdds_3.6.1.sh --gcc 11 -d tmp/source_code -o tmp/thirdparty
# Clang 同理：./scripts/build_fastdds_3.6.1.sh --clang 15 -d tmp/source_code -o tmp/thirdparty
```

参数说明：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--gcc N` / `--clang N` | gcc 11 | 编译器族与版本：gcc 9/10/11/12/13 或 clang 11/12/13/14/15；产物落 `<o>/<族>-<N>/`，构建目录落 `<d>/build-<族>-<N>/`，两族并存互不覆盖 |
| `-d DIR` | `tmp/source_code` | 源码目录（内含压缩包；相对路径按仓库根解析） |
| `-o DIR` | `tmp/thirdparty` | 输出根目录（thirdparty 风格；相对路径按仓库根解析） |
| `-j N` | `nproc` | C++ 编译并行线程数 |

脚本自动完成的防护（无需干预，了解即可）：

- 强制 foonathan_memory_vendor 走 vendored 构建，并屏蔽 CMake 包注册表与 `/opt/ros/*` 前缀，防止机器上 ROS Humble 安装树的旧版 foonathan/fastcdr 泄漏进构建；
- 编译器通过 `CC/CXX` 环境变量透传给 vendor 的 ExternalProject 内层构建；
- foonathan 显式 `BUILD_SHARED_LIBS=ON`，与参考树动态库形态一致。

### 第 3 步：等待编译完成

C++ 三件（foonathan_memory_vendor → fastcdr → fastdds）依次 cmake 编译安装到同一个 install 树；随后 SWIG Python 绑定；最后 gradle 构建 fastddsgen.jar。8 线程下全程约 6-10 分钟（首次 gradle 需额外下载发行版）。

### 第 4 步：确认产物并替换 thirdparty

脚本自检通过后打印输出树布局。编译产物按 GCC 版本分代存放（不同代并存互不覆盖；Gen 为 Java 产物与编译器无关，随代归档使整代自包含便于打包）：

```
<输出根>/
├── gcc-11/  clang-15/                        # 代目录按 <编译器族>-<版本> 命名，整代自包含，与仓库 thirdparty/ 同构
│   ├── Fast-DDS-3.6.1/install/              # foonathan_memory + fastcdr + fastdds
│   │   ├── bin/  include/  lib/  share/  tools/
│   ├── Fast-DDS-python-2.6.1/install/       # lib/python3.10/site-packages/fastdds + cmake 配置
│   └── Fast-DDS-Gen-4.3.0/                  # scripts/ + share/fastddsgen/java/fastddsgen.jar
└── gcc-10/                                  # 换 --gcc 10 再跑一次即并存的另一代（Gen 也随代归档，便于打包）
```

确认无误后将目标代的编译产物整体覆盖仓库 `thirdparty/`（切换基线 = 换拷贝哪一代）：

```bash
cp -r tmp/thirdparty/gcc-11/Fast-DDS-3.6.1 thirdparty/
cp -r tmp/thirdparty/gcc-11/Fast-DDS-python-2.6.1 thirdparty/
cp -r tmp/thirdparty/gcc-11/Fast-DDS-Gen-4.3.0 thirdparty/
# 三条命令即整代切换；gen 为 Java 产物与编译器无关，随代归档仅为打包自包含
```

替换后按既有流程使用（见 [thirdparty 使用说明](../../thirdparty/docs/fastdds_readme.md)）；重新安装到 `/opt/yomk` 走仓库根 `build_ubuntu.sh` 的 install 规则。

## 预期输出

关键输出节点（完整日志见运行输出重定向文件，单组件日志在 `tmp/source_code/build-gcc-<N>/<名称>-*.log`，构建目录同样按 GCC 分代 `build-gcc-<N>/`）：

```
[INFO] 探测到版本: Fast-DDS 3.6.1 / fastcdr 2.3.5 / foonathan_memory_vendor 1.4.1 / python 2.6.1 / gen 4.3.0
[INFO] 解压 Fast-DDS-3.6.1.tar.gz ...
[INFO] ==== 编译安装 fastdds（gcc-11，8 线程）====
[INFO] ==== fastdds 完成 ====
[INFO] 校验通过：Fast-DDS 安装树齐全（gcc-11 代：<输出根>/gcc-11/）
[INFO] GCC 版本确认：GCC: (Ubuntu 11.4.0-1ubuntu1~22.04.3) 11.4.0
[INFO] 校验通过：Fast-DDS-python 绑定已生成
[INFO] 校验通过：fastddsgen.jar 已生成（gcc-11 代内）
[INFO] 完成。将 gcc-11 代的产物覆盖 thirdparty 即可切换基线（整代自包含，可直接打包）：
```

建议的逐项验证（与仓库 `thirdparty/` 参考树比对）：

| 验证项 | 方法 |
|---|---|
| C++ 安装树可用 | 任意示例工程 `cmake -DCMAKE_PREFIX_PATH=<输出根>/Fast-DDS-3.6.1/install` 后编译链接 |
| Python 绑定可用 | `PYTHONPATH=<输出根>/Fast-DDS-python-2.6.1/install/lib/python3.10/site-packages python3 -c "import fastdds"` |
| gen 可用 | `java -jar <输出根>/Fast-DDS-Gen-4.3.0/share/fastddsgen/java/fastddsgen.jar -version` 输出版本号 |
| 布局一致 | 对两棵树 `find . \| sort` 后 diff；已知良性差异：参考树含运行期 `__pycache__` 缓存、cmake 配置文件 `noconfig/release` 后缀差异（参考树未记录 build type） |

## 常见错误与排障

| 现象 | 原因与处理 |
|---|---|
| 报「apt 源中没有 g++-13」 | Ubuntu 22.04 默认源最高 gcc-12：改用 9-12，或添加 ubuntu-toolchain-r/test PPA / 使用 Ubuntu 24.04（官方兼容表：Fast DDS 3.6.x Tier 1 为 GCC 11.4 与 13.2，9/10/12 实测可编译） |
| 报「未在 <目录> 找到 Fast-DDS-<版本号>.tar.gz」 | 源码目录缺压缩包或路径传错：核对 `-d` 指向与 6 个压缩包是否齐全 |
| 报「解压后未得到目录 …（压缩包顶层名与包名不一致）」 | 压缩包不是官方原版（可能被重打包）：换用官方发布包 |
| fastdds 配置失败且日志显示找到 ROS 路径的 foonathan | 脚本已内置屏蔽（包注册表关闭 + `/opt/ros/humble` 忽略）；若 ROS 安装在其他前缀，在脚本 `build_install` 的 `CMAKE_IGNORE_PREFIX_PATH` 中追加该前缀 |
| fastdds-gen 编译失败（gradle 报 submodule） | gen 源码树被手工改动过（丢失脚本生成的本地 git 仓）：删除 `tmp/source_code/Fast-DDS-Gen-<版本>` 目录重跑，脚本会重新解压并初始化 |
| gradle 卡在下载 | 首次构建需联网拉取 gradle 发行版与依赖；代理环境配置 `GRADLE_OPTS` 后重跑 |
| 重跑时想强制重编 | 删除 `tmp/source_code/build/` 下对应包的构建目录即可（源码目录保留则跳过解压，属预期幂等行为） |
| 重跑时想换新版本 | 直接把新版本压缩包放入 `-d` 目录（旧版本可共存，自动取最高版本） |

## 延伸阅读

- [thirdparty 使用说明](../../thirdparty/docs/fastdds_readme.md)——重建产物的使用方法（C++ 示例编译、Python 绑定、fastddsgen 生成代码）
- [setup-and-build.md](./setup-and-build.md)——YomkDds 扩展自身的编译安装
- [返回手册入口](./README.md)——查看完整学习路径与场景导航
