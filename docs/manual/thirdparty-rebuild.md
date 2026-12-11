# 使用手册：第三方库从源码重建（thirdparty）

> **本文档覆盖范围**：用 `scripts/build_fastdds_3.6.1.sh` 从 eProsima 官方发布压缩包重建 `thirdparty/` 下的 Fast DDS 三件套（C++ 库、Python 绑定、Gen 代码生成器），支持指定 GCC 版本编译，编译产物按 GCC 版本分代存放于 `<o>/gcc-<N>/`。适用于需要换编译器版本重编第三方库、离线重建、或升级第三方版本的场景。YomkDds 自身的编译安装不在本文档范围（见 [setup-and-build.md](./setup-and-build.md)）。

## 目标

按本文档操作完后，你将得到：

1. 一棵由指定编译器从源码编译出的代目录，直接落仓库 `thirdparty/<族>-<N>/`（`gcc-11/`、`clang-15/` 等，Gen 随代归档），build_ubuntu.sh 多编译器模式按此解析；
2. 一套可复用的源码工作区：官方发布压缩包保留在源码目录，脚本按需解压同名目录，重跑幂等；
3. 三个组件全部通过脚本自检：C++ 库、Python 绑定、fastddsgen。

## 前提与准备

| 依赖 | 要求 | 说明 |
|---|---|---|
| 源码压缩包（7 个） | eProsima 官方发布 `*.tar.gz`，放入源码目录（默认 `tmp/source_code`） | `Fast-DDS-<v>`、`Fast-CDR-<v>`、`foonathan_memory_vendor-<v>`、`memory-<v>`（vendor ExternalProject 克隆的 foonathan_memory 源码，获取见第 1 步）、`Fast-DDS-python-<v>`、`Fast-DDS-Gen-<v>`、`IDL-Parser-<v>`（gen 的子模块依赖）；压缩包名与解压目录名必须一致（官方包天然满足） |
| swig 4.0.2 deb | 放入源码目录（YomkDds 提供，获取见第 1 步） | swig 只认 4.0.2：系统 swig 已是 4.0.2 则直接用；否则从该 deb 自动安装（免联网，按本机架构匹配）。缺失时第一步预检即报错 |
| gcc-N / g++-N 或 clang-N / clang++-N | `--gcc` / `--clang` 指定的版本 | 缺失时脚本自动 apt 安装；Ubuntu 22.04 默认源 gcc 只有 9/10/11/12（13 需 xPack 工具链或 PPA），clang 11-15 齐备 |
| 系统库 | libasio-dev、libtinyxml2-dev、libssl-dev | 脚本按头文件探测（`/usr/include/asio.hpp` 等），缺失时自动 apt 补齐 |
| python3-dev | 与系统 Python 匹配 | Python 绑定编译依赖 |
| Java | 17 及以上 | 仅 Fast-DDS-Gen 的 gradle 构建需要；gradle 发行版未缓存时首次构建联网下载（脚本会先询问，缓存于 `~/.gradle` 后离线可用） |
| CMake | ≥ 3.24（Fast-DDS-python 要求） | 本仓库环境实测 cmake 4.x 可用 |

不需要预装 YomkServer，`YOMK_PREFIX_PATH` 与本文档无关。

### 依赖自动安装矩阵

所有依赖均可在「编译环境确认」环节经一次 `y` 同意后自动安装；标 deb 的为 YomkDds 随发布提供（放入源码目录，免联网）：

| 依赖 | Ubuntu 22.04 | Ubuntu 24.04 | 不可 apt 时的方案 |
|---|---|---|---|
| gcc-9 / 10 / 11 / 12 / 13 | 9-12 ✓ / 13 经 PPA | 9-16 ✓ | 22.04 的 gcc-13：脚本自动添加 ubuntu-toolchain-r/test PPA 后安装 |
| clang-11 / 12 / 13 / 14 / 15 | ✓ | ✓ | — |
| cmake ≥3.24（python 绑定要求） | 源为 3.22 → 自动 `pip install --user cmake`（免 sudo） | ✓ 3.28 | pip 不可用时改用 Kitware APT 源（手动） |
| openjdk-17+（仅 gen） | ✓ | ✓ | — |
| git / python3-dev / python3-pip | ✓ | ✓ | — |
| libasio-dev / libtinyxml2-dev / libssl-dev | ✓ | ✓ | — |
| swig 4.0.2 | ✓（swig4.0 包） | ✗（默认 4.2.0） | **deb（YomkDds 提供，放源码目录自动安装，免联网）**；或源码编译 |
| gradle 发行版 | 联网下载（y 同意后），`~/.gradle` 缓存 | 同左 | 离线机器从在线机拷贝 `~/.gradle` |
| 源码压缩包 ×7 | **YomkDds 提供，禁联网** | 同左 | 缺失即预检报错 |

> gcc-13 的编译器指纹为 xPack/PPA 构建版本时，产物功能一致（十编译器适配矩阵已覆盖）。

## 分步操作

### 第 1 步：放置压缩包与 swig deb

把官方发布压缩包放入源码目录（路径可自定义，下文以默认值为例）：

```bash
mkdir -p tmp/source_code
cp Fast-DDS-3.6.1.tar.gz tmp/source_code/
# 其余 6 个压缩包同理（Fast-CDR / foonathan_memory_vendor / memory /
# Fast-DDS-python / Fast-DDS-Gen / IDL-Parser）
```

其中 `memory-vendor-1.4.1.tar.gz` 来自 GitHub 直链（下载后把顶层目录 `memory-vendor-1.4.1` 改名为 `memory-1.4.1` 再打包，或用等效命令）：

```bash
git clone --depth 1 --branch vendor-1.4.1 https://github.com/eProsima/memory.git memory-1.4.1
tar czf memory-1.4.1.tar.gz --exclude='.git' memory-1.4.1
```

swig 4.0.2 deb 同样放入源码目录（按目标机架构选择，amd64 如下；deb 安装失败的源码编译兜底见排障表）：

```bash
wget http://archive.ubuntu.com/ubuntu/pool/universe/s/swig/swig4.0_4.0.2-1ubuntu1_amd64.deb
```

**版本钉死**：脚本以自身命名的 3.6.1 基线校验源码——7 个压缩包必须齐全，已解压目录会用源码内的版本声明复核，缺失或版本不符直接报错（不做自动探测）。升级第三方版本时，复制脚本（如 `build_fastdds_3.7.0.sh`）修改其中钉死的版本常量即可。

### 第 2 步：运行重建脚本

```bash
# 产物直接落仓库 thirdparty/<族>-<N>/（-o 固定指仓库 thirdparty/）
./scripts/build_fastdds_3.6.1.sh --gcc 11 -d tmp/source_code -o thirdparty
# Clang 同理：./scripts/build_fastdds_3.6.1.sh --clang 15 -d tmp/source_code -o thirdparty
```

参数说明：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--gcc N` / `--clang N` | gcc 11 | 编译器族与版本：gcc 9/10/11/12/13 或 clang 11/12/13/14/15；产物落 `<o>/<族>-<N>/`，构建目录落 `<d>/build-<族>-<N>/`，两族并存互不覆盖 |
| `-d DIR` | `tmp/source_code` | 源码目录（内含压缩包；相对路径按仓库根解析） |
| `-o DIR` | `<仓库根>/thirdparty` | 输出根目录：代目录直接落 `thirdparty/<族>-<N>/`，build_ubuntu.sh 多编译器模式按此解析 |
| `-j N` | `nproc` | C++ 编译并行线程数 |

脚本自动完成的防护（无需干预，了解即可）：

- 强制 foonathan_memory_vendor 走 vendored 构建，并屏蔽 CMake 包注册表与 `/opt/ros/*` 前缀，防止机器上 ROS Humble 安装树的旧版 foonathan/fastcdr 泄漏进构建；
- 编译器通过 `CC/CXX` 环境变量透传给 vendor 的 ExternalProject 内层构建；
- foonathan 显式 `BUILD_SHARED_LIBS=ON`，与参考树动态库形态一致。

**离线语义**：备齐 7 个压缩包后**编译全程零联网**（实测于断网命名空间）——vendor 包对 foonathan_memory 源码的获取经 `GIT_CONFIG_GLOBAL` 重定向到本地文件仓；仅两处环境准备可能联网：编译器/系统依赖缺失时的 apt 安装（需确认），gradle 发行版首次下载（`~/.gradle` 缓存后离线可用）。

### 第 3 步：等待编译完成

C++ 三件（foonathan_memory_vendor → fastcdr → fastdds）依次 cmake 编译安装到同一个 install 树；随后 SWIG Python 绑定；最后 gradle 构建 fastddsgen.jar。8 线程下全程约 6-10 分钟（首次 gradle 需额外下载发行版）。

### 第 4 步：确认产物

脚本自检通过后打印输出树布局。产物**直接落仓库 `thirdparty/` 下的代目录**（无中转、无需拷贝；Gen 为 Java 产物与编译器无关，随代归档使整代自包含）：

```
thirdparty/
├── gcc-11/                                  # 仓库自带预编译基线（与本脚本产物同构）
│   ├── Fast-DDS-3.6.1/install/              # foonathan_memory + fastcdr + fastdds
│   │   ├── bin/  include/  lib/  share/  tools/
│   ├── Fast-DDS-python-2.6.1/install/       # lib/python3.10/site-packages/fastdds + cmake 配置
│   └── Fast-DDS-Gen-4.3.0/                  # scripts/ + share/fastddsgen/java/fastddsgen.jar
└── gcc-10/  clang-15/ ...                   # 换 --gcc/--clang 再跑即并存的另一代
```

重编即生效：默认模式（无参）自动探测系统默认编译器并使用 `thirdparty/<族>-<N>/` 对应代——把系统默认编译器对应的代编进 thirdparty/ 后，`./build_ubuntu.sh` 无参即同编译器构建；也可显式 `./build_ubuntu.sh --<族> <N>` 指定（构建/安装全落 `build-<族>-<N>/` 分代目录，不触碰 /opt/yomk）。代缺失时默认模式 configure 报错（不回退混编）。重编产物的使用方法见 [thirdparty 使用说明](../../thirdparty/docs/fastdds_readme.md)。

## 预期输出

关键输出节点（完整日志见运行输出重定向文件，单组件日志在 `tmp/source_code/build-gcc-<N>/<名称>-*.log`，构建目录同样按 GCC 分代 `build-gcc-<N>/`）：

```
[INFO] 源码检查通过: 7 个压缩包齐全（Fast-DDS 3.6.1 配套依赖集），版本声明一致
[INFO] 编译环境检查通过（gcc-11 11）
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
| 报「源码压缩包检查失败」并列出缺失/版本不符项 | 源码目录缺压缩包或解压目录版本不符：核对 `-d` 指向与 7 个压缩包是否齐全（含 `memory-vendor-1.4.1.tar.gz`） |
| 报「解压后未得到目录 …（压缩包顶层名与包名不一致）」 | 压缩包不是官方原版（可能被重打包）：换用官方发布包 |
| fastdds 配置失败且日志显示找到 ROS 路径的 foonathan | 脚本已内置屏蔽（包注册表关闭 + `/opt/ros/humble` 忽略）；若 ROS 安装在其他前缀，在脚本 `build_install` 的 `CMAKE_IGNORE_PREFIX_PATH` 中追加该前缀 |
| fastdds-gen 编译失败（gradle 报 submodule） | gen 源码树被手工改动过（丢失脚本生成的本地 git 仓）：删除 `tmp/source_code/Fast-DDS-Gen-<版本>` 目录重跑，脚本会重新解压并初始化 |
| gradle 提示「是否允许联网下载」 | gradle 发行版未缓存时的首次构建确认门：同意 y 即下载并缓存（`~/.gradle`，此后离线可用）；选 n 或离线环境时，从在线机拷贝 `~/.gradle/wrapper/dists/gradle-9.2.1-bin` 目录后重跑（脚本会先询问，见前提表 Java 行） |
| 重跑时想强制重编 | 删除 `tmp/source_code/build/` 下对应包的构建目录即可（源码目录保留则跳过解压，属预期幂等行为） |
| 报「系统 swig 非 4.0.2 且源码目录缺少 swig deb」 | 源码目录缺 `swig4.0_*_<架构>.deb`：按第 1 步下载放入后重跑 |
| swig deb 安装失败（依赖缺失且离线） | 改用源码编译兜底：`wget https://github.com/swig/swig/archive/refs/tags/v4.0.2.tar.gz && tar xzf v4.0.2.tar.gz && cd swig-4.0.2 && ./configure --prefix=/opt/swig-4.0.2 --without-pcre && make -j$(nproc) && sudo make install && export PATH=/opt/swig-4.0.2/bin:$PATH`（`--without-pcre` 零外部依赖，装出 `/opt/swig-4.0.2/bin/swig` 即 4.0.2，写入 `~/.bashrc` 持久化后重跑） |
| 重跑时想强制重编 | 删除 `tmp/source_code/build-<族>-<N>/` 下对应包的构建目录即可（源码目录保留则跳过解压，属预期幂等行为） |
| 重跑时想换新版本 | 复制脚本并修改其中钉死的版本常量（脚本名与基线绑定），放入对应版本压缩包后重跑 |

## 延伸阅读

- [thirdparty 使用说明](../../thirdparty/docs/fastdds_readme.md)——重建产物的使用方法（C++ 示例编译、Python 绑定、fastddsgen 生成代码）
- [setup-and-build.md](./setup-and-build.md)——YomkDds 扩展自身的编译安装
- [返回手册入口](./README.md)——查看完整学习路径与场景导航
