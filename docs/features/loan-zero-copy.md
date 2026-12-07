# 功能文档：Loan 借出零拷贝发布

> **本文档覆盖范围**：Loan 借出发布缓冲的机制语义（借出 → 填值 → 发布/归还）、`/loan` 与 `/return_loan` 两个端点的契约、Fast-DDS-python 绑定差异告知（借出/归还通道恒不可用的当前能力边界）与业务的判空回退编程模式。发布普通路径见 [core-communication.md](./core-communication.md)。

## 一、功能定位

Loan（借出）是 DDS 的零拷贝发布通道：writer 直接从发布池借出样本，业务就地填值后发布，免除普通路径的「caller 构造实例 → 中间件序列化拷贝」过程。YomkDds 以 `/loan`（借出）与 `/return_loan`（归还）两个端点暴露该能力，builder 侧提供 `loan()` 与 `sample(s).return_loan()` 两个终结。

**当前能力边界（差异告知，源码 `FastDDSNode.py` 文件头同源）**：绑定 Fast-DDS-python 2.6.1 未暴露可用借出通道——`DataWriter.loan_sample` 的 `void*&` 出参在 Python 侧无可写引用类型，`discard_loan` 未暴露。因此：

- `loan()` **恒返回 None**（借出恒失败）；
- `return_loan()` **恒失败**（绑定缺归还通道）——借出恒失败场景下业务无样本可归还，判空分支已覆盖；
- 业务以**判空分支回退普通发布路径**为标准编程模式（模式本身为永久契约：借出可用时零拷贝、不可用时回退，无需改代码）。

## 二、能力清单

| 能力 | builder 终结 | 端点 | 返回 |
|---|---|---|---|
| 借出发布缓冲 | `dds().node(n).topic(t).loan()` | `/loan` | 借出样本指针（**唯一非 Response 终结**，判空即失败判定） |
| 归还未发布的借出缓冲 | `dds().node(n).topic(t)[.sample(s)].return_loan()` | `/return_loan` | Response |

## 三、使用方式概述

标准编程模式（判空回退，examples/example_yomk_dds_topic_loan.py 演示）：

```python
# 借出发布缓冲：唯一非 Response 终结——返回样本判空即失败判定
sample = dds().node("my_node").topic("chatter").loan()
if sample is None:
    # 借出失败：回退普通发布路径
    msg = YomkDdsStd.MString()
    msg.data("hello")
    dds().node("my_node").topic("chatter").data(msg).publish()
else:
    # 借出成功（当前绑定下不可达）：就地填值后经 /publish 发布
    sample.data("hello")
    dds().node("my_node").topic("chatter").data(sample).publish()

# 归还未发布的借出缓冲（Response 终结）——归还成功后样本指针即失效，不得再访问
dds().node("my_node").topic("chatter").sample(sample).return_loan()
```

## 四、参数与约束

### 4.1 借出（loan）

- 前提：主题须先经 `create_pub_topic` 注册。
- plain 类型 + 池有富余才可借出；非 plain 类型或池耗尽即失败（回退普通发布路径）。
- 借出样本在发布/归还前归 caller 填值；**每次 `write` 后样本即被中间件收回，须重新借出**。
- 端点成功时 `Response.data` 为 `LoanSample` 包（`sample` 字段承载样本）；builder 侧解包后直返样本指针。

### 4.2 归还（return_loan）

- 仅归还未发布的借出缓冲；**已发布的样本不经此归还（发布即交回中间件）**。
- 归还成功后样本指针即失效，不得再访问。
- 未累积 `sample()` 不做 builder 侧拦截（对齐公共行为），由节点层失败逐字回显。

## 五、错误与边界行为

| 场景 | 契约 |
|---|---|
| 节点不存在 | `Failed`，`node [<name>] not exists` |
| 主题未注册 | `Failed`，`loan [<t>] failed on node [<n>]` / `returnLoan [<t>] failed on node [<n>]` |
| 样本空（归还） | `Failed`，同上（样本空归因） |
| 绑定缺借出通道 | `loan()` 恒返回 None（builder 侧）；服务层恒失败并附回退提示日志 |
| 绑定缺归还通道 | `return_loan()` 恒失败回显失败原因 |

## 六、与其他功能的关系

- 与普通发布路径共享同一主题注册与 writer（`create_pub_topic` 先行），见 [core-communication.md](./core-communication.md)。
- `yomkdds_build_idl.sh` 的 `-de final` 生成选项即 loan 支持（IDL 类型工程的生成形态），见手册 [idl-type-install.md](../manual/idl-type-install.md)。

## 七、教程链接

- 判空回退模式实操：[loan-tutorial.md](../manual/loan-tutorial.md)

返回[功能文档入口](./README.md)。
