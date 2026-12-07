# 使用手册：安装 IDL 自定义类型

> **本文档覆盖范围**：用 `yomkdds_build_idl.sh` 把自定义 IDL 一键生成/编译/安装为可 import 的消息类型工程（支持 loan）、`yomk/dds_idl/` 类型域的命名空间设计与使用约束。安装扩展本体见 [setup-and-build.md](./setup-and-build.md)；类型在发布订阅中的使用见 [quick-start.md](./quick-start.md)。

## 目标

完成本文档后，你将：

1. 把一个 `.idl` 文件一键生成/编译/安装为 Python 模块，任意终端可 `from yomk.dds_idl.<文件名> import <类型名>`；
2. 理解 Python 侧模块名的唯一决定因素（IDL 文件名）与两条使用约束；
3. 会用增量编译复用生成目录加速迭代。

## 前提与准备

- YomkDds 扩展已安装（[setup-and-build.md](./setup-and-build.md)）；
- 依赖：`cmake` / `python3` / `g++` / `swig` / `python3-dev` / `java 17`（fastddsgen 运行时）；
- 生成工具仅使用**安装树内的 fastddsgen**（`$YOMK_PREFIX_PATH/scripts/fastddsgen`），不使用源码 `thirdparty/` 中的。

## 分步操作

### 第 1 步：编写 IDL 放入 idl/ 目录

```bash
$EDITOR idl/<新名称>.idl
```

module 声明层级随意（安装时会自动剥离/合并），但**文件名必须全局唯一**（约束见下文「命名空间设计」）。参考现有 `idl/std_msgs.idl`（`module yomk { module dds_idl { module std_msgs { struct MString ... } } }`）。

### 第 2 步：一键生成/编译/安装

```bash
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl                       # 交互输入安装路径
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl -p /opt/yomk          # 推荐：-p 指定（可 tab 补全）
bash scripts/yomkdds_build_idl.sh idl/std_msgs.idl -p /opt/yomk -d build_idl/std_msgs
```

- `-p`：安装前缀（缺省交互输入，取 `$YOMK_PREFIX_PATH`）；交互输入时若前缀父目录不存在会判定为疑似拼写错误并拒绝；
- `-d`：固定生成目录（复用增量编译，目录不存在则创建，父目录须已存在）；缺省当前目录 `./build_idl_<YYYYMMDD_HHMMSS>/`（被 `.gitignore` 的 `build*/` 规则忽略）；
- 调试输入链路：`INSTALL_IDL_DEBUG=1 bash scripts/yomkdds_build_idl.sh ...`。

脚本流程与产物：

1. **生成**：生成目录内创建类型工程（`fastddsgen -python -d . -de final <idl>`，`-de final` 即 loan 支持）；复用目录时以 `.idl_sha` 快照比对——IDL 未变跳过重新生成、保留产物原 mtime，后续 `cmake --build` 增量秒级完成（避免 SWIG 大文件全量重编）；工程可重复编译，留作源码归档或删除均可；
2. **编译**：生成目录内 cmake 配置/编译；自定义前缀无 Fast-DDS 安装树时，依赖解析自动回退框架前缀（`$YOMK_PREFIX_PATH`）；
3. **安装 + 校正**：C++ 类型库落 `<前缀>/lib/`、C++ 头文件（`<IDL文件名>.hpp` / `<IDL文件名>PubSubTypes.hpp`）落 `<前缀>/include/yomk/dds_idl/`（ldconfig 刷新，免密 sudo 可用则自动执行）；Python 模块自动校正 Debian `posix_local` scheme 的 `local/.../dist-packages` 偏移，落 `<前缀>/lib/pythonX.Y/site-packages/yomk/dds_idl/`。

安装也可走全量重建（对 `idl/*.idl` 逐个执行）：

```bash
./build_ubuntu.sh
```

### 第 3 步：导入验证与使用

```bash
python3 -c "from yomk.dds_idl.<新名称> import <类型名>"
```

生成的类型字段走 getter/setter：

```python
from yomk.dds_idl.std_msgs import MString

data = MString()
data.data("hello")    # 字段写入走 setter
data.data()           # 字段读取走 getter，返回 'hello'
```

脚本收尾会打印本次实际的落点与导入形态，并做导入冒烟（通过才 exit 0）。

## 预期输出

- 脚本依次输出：fastddsgen 生成 → cmake 编译 → 安装落点（lib/include/site-packages 三处）→ 导入冒烟通过（exit 0）；
- 导入验证打印类名无异常即成功。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| `fastddsgen` 运行失败 | 确认 java 17 就位（fastddsgen 运行时）与安装树内 `$YOMK_PREFIX_PATH/scripts/fastddsgen` 存在 |
| 前缀父目录不存在被拒 | 交互输入疑为拼写错误——改用 `-p` 显式指定或先创建目录 |
| 导入冒烟失败且提示遮蔽 | 自定义前缀仅含 msg 模块、未完整部署扩展域时，框架侧 `yomk.dds` 常规包（PEP 420）会遮蔽 `yomk/dds_idl` 命名空间段——需向该前缀完整部署扩展域，并将其 site-packages 挂在框架之前：`export PYTHONPATH=<自定义前缀>/lib/pythonX.Y/site-packages:$PYTHONPATH` |
| 两个 IDL 类型互相覆盖 | Python 模块目录按文件名落位且安装时覆盖同名目录——文件名须全局唯一 |

## 命名空间设计（重要，先读这段再写 IDL）

**Python 模块名只由 IDL 文件名决定，IDL 里声明的 module 链不体现在 Python 侧。**

以 `idl/std_msgs.idl`（`module yomk { module dds_idl { module std_msgs { struct MString ... } } }`）为例：

| 消费侧 | 命名空间形态 |
| --- | --- |
| C++（生成的头文件/库） | 完整保留 module 层级：`namespace yomk::dds_idl::std_msgs`，`#include <yomk/dds_idl/std_msgs.hpp>` |
| Python（安装后的模块） | 只剩文件名一层：`from yomk.dds_idl.std_msgs import MString` |

**为什么这样设计**：安装目的地 `yomk/dds_idl/` 本身已经表达了类型域层级（与 IDL module 链 `yomk/dds_idl` 对应）；若再把 IDL 的 module 链叠加为目录层级，会得到 `yomk/dds_idl/yomk/dds_idl/std_msgs/std_msgs` 这样的多层嵌套（实际踩过的坑）。且 SWIG 生成的 Python 代理本来就是扁平的——module 声明在 Python 侧从来不产生类的命名空间，只产生目录嵌套，保留它徒增层级。

由此两条使用约束：

1. **IDL 文件名必须全局唯一**：Python 模块目录按文件名落位，且安装时覆盖同名目录——两个 module 链不同但文件名相同的 IDL，后装的覆盖先装的；
2. **不要指望用 module 声明做 Python 侧的业务分层**：想按业务拆分模块，就拆成多个 `.idl` 文件（每个文件 = `yomk/dds_idl/` 下一个模块）。

安装脚本会自动完成上述剥离/合并（含 module 链与扩展域同名的父目录、剩余 module 层与文件名工程目录同名如 `std_msgs/std_msgs` 的情况），用户无需关心 module 声明怎么写——**最终一律单层落在 `yomk/dds_idl/<IDL文件名>/`**。

## 延伸阅读

- 类型在发布订阅中的使用：[quick-start.md](./quick-start.md)
- loan 支持与类型生成选项的关系：[loan-tutorial.md](./loan-tutorial.md)

返回[手册入口](./README.md)。
