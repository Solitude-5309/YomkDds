# thirdparty/test —— 第三方库验证样例（仓库自建，非上游内容）

本目录存放**仓库作者自建**的第三方库冒烟验证样例，用途：验证 thirdparty 下
重建/安装的第三方库可用（编译、链接、运行）。全部样例均为仓库自建（含
mcap_example / nlohmann_json_example——两库的说明文档也由仓库编写，见
`thirdparty/docs/`），不随 build_fastdds_3.6.1.sh 重建产出，也不参与 install 规则。

代目录（gcc-11 等，<编译器族>-<版本> 命名）保持**纯脚本产物**：目录内无任何仓库
自建内容，重建 + 拷贝零偏差。

| 目录 | 验证对象 | 说明 |
|---|---|---|
| [fastdds-3.6.1_hello_world](./fastdds-3.6.1_hello_world) | Fast-DDS-3.6.1 C++ 库 | 官方 HelloWorld 示例改配置版，编译链接 + 双终端收发冒烟 |
| [fastdds-3.6.1_python_hello_world](./fastdds-3.6.1_python_hello_world) | Fast-DDS-python-2.6.1 绑定 | 官方 Python 示例，绑定模块预生成于 `generated_code/` |
| [mcap_example](./mcap_example) | mcap 头库（thirdparty/mcap） | 仓库自建示例：写入 example.mcap 后读回打印消息清单 |
| [nlohmann_json_example](./nlohmann_json_example) | nlohmann_json 头库（thirdparty/nlohmann_json） | json 解析/访问/修改/序列化常用流演示 |

## 构建（C++）

```bash
cmake -S thirdparty/test/fastdds-3.6.1_hello_world -B build/thirdparty_hello_world \
    -DCMAKE_PREFIX_PATH=/opt/yomk
cmake --build build/thirdparty_hello_world -j
# 双终端分别运行 build/thirdparty_hello_world/hello_world subscriber / publisher
```

## 构建（Python 绑定模块）

```bash
cmake -S thirdparty/test/fastdds-3.6.1_python_hello_world/generated_code \
    -B build/thirdparty_python_hello -DCMAKE_PREFIX_PATH=/opt/yomk
cmake --build build/thirdparty_python_hello -j
# 运行方法见 thirdparty/docs/fastdds_readme.md 的 Python 示例一节
```

> 重建 thirdparty 后的冒烟验证即用本目录（重建 → 构建 → 运行 → 确认 matched）。
