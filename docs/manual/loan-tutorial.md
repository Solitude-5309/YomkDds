# 使用手册：Loan 零拷贝教程

> **本文档覆盖范围**：借出（loan）零拷贝发布的完整流程——借出 → 填值 → 发布、借出失败的判空回退模式、不发布样本的归还（discard），以及 plain / 非 plain 类型的借出差异与当前绑定能力边界。机制契约见 [../features/loan-zero-copy.md](../features/loan-zero-copy.md)；随库示例 `examples/example_yomk_dds_topic_loan.py` 为完整对照。

## 目标

完成本文档后，你将：

1. 写出借出发布的标准判空回退代码（借出可用走零拷贝、不可用无缝回退普通发布）；
2. 理解当前绑定形态下借出通道的实际行为（恒返回 None）与该模式为何仍是永久契约；
3. 会做借出后不发布的归还（避免发布池泄漏）。

## 前提与准备

- 已按 [quick-start.md](./quick-start.md) 跑通发布订阅；
- 主题注册先行（`create_pub_topic`），借出/发布/归还都作用在已注册主题上；
- loan 生成的类型工程须带 `-de final` 选项（`yomkdds_build_idl.sh` 默认即含，见 [idl-type-install.md](./idl-type-install.md)）。

## 分步操作

### 第 1 步：认识借出与回退的两条路径

```python
# plain 类型（纯基础字段，如 MInt32）：理论可 loan；非 plain 类型（含 string/序列，
# 如 MString）：不可 loan。无论哪种，loan() 返回 None 都统一走同一回退分支
loan_sample = dds().node("node0").topic("loan_topic").loan()
if loan_sample is None:
    # 回退普通发布路径（判空分支）
    msg = YomkDdsStd.MInt32()
    msg.data(100)
    dds().node("node0").topic("loan_topic").data(msg).publish()
else:
    # 借出成功：池内样本直接填值，免构造免序列化
    loan_sample.data(100)
    dds().node("node0").topic("loan_topic").data(loan_sample).publish()
```

### 第 2 步：运行随库示例观察两条路径

```bash
python3 examples/example_yomk_dds_topic_loan.py
```

示例对同一节点注册两个主题对照演示：

- `fallback_topic`（MString，非 plain）：借出返回 None（预期）——打印判空回退提示（该段只演示借出判空，不实际发布；回退发布形态见第 1 步代码）；
- `loan_topic`（MInt32，plain）：循环执行借出 → 填值 → 发布；借出返回 None 时打印回退提示并退出循环；
- `discard` 段：借出后不发布，经 `sample(s).return_loan()` 归还缓冲（否则发布池泄漏）。

### 第 3 步：借出样本的生命周期（发布路径）

```python
for i in range(5):
    loan_sample = dds().node("node0").topic("loan_topic").loan()  # 每次重新借出
    if loan_sample is None:
        break
    loan_sample.data(100 + i)
    dds().node("node0").topic("loan_topic").data(loan_sample).publish()
    # 每次发布后样本即被中间件收回，须重新借出——不要缓存样本跨次发布
```

### 第 4 步：借出后不发布须归还（discard）

```python
loan_sample = dds().node("node0").topic("loan_topic").loan()
if loan_sample is not None:
    # 不发布就归还：样本交回 writer 池，归还成功后指针即失效
    dds().node("node0").topic("loan_topic").sample(loan_sample).return_loan()
```

已发布的样本**不经** `return_loan()` 归还（发布即交回中间件）。

## 预期输出

当前绑定形态下（Fast-DDS-python 2.6.1 未暴露可用借出/归还通道），示例输出两条路径均为判空回退形态：

```
[ExampleYomkDdsTopicLoan] === loan fallback (non-plain MString) ===
[ExampleYomkDdsTopicLoan] 非 plain MString 借出样本=None（预期为 None，回退普通发布路径）
[ExampleYomkDdsTopicLoan] === loan publish (plain MInt32) ===
[ExampleYomkDdsTopicLoan] [SEND] 借出失败: 第 0 次 loan 返回 None（判空回退普通发布路径）
...
```

订阅端对两种发布路径透明接收（`[RECV]` 计数正常），无需感知发送侧用了哪条路径。

## 常见错误与排障

| 现象 | 排障 |
|---|---|
| `loan()` 恒返回 None | 当前绑定未暴露借出通道（`DataWriter.loan_sample` 的 `void*&` 出参在 Python 侧无可写引用类型）——判空回退普通发布路径即可，业务代码无需改动，绑定升级后自动切到零拷贝 |
| `return_loan()` 恒失败 | 同源差异：绑定未暴露 `discard_loan`；借出恒失败场景下业务无样本可归还，判空分支已覆盖 |
| 借出后样本值丢失 | 每次发布后样本即被中间件收回——须重新借出，不得缓存复用 |
| 归还后再访问样本崩溃/读到脏值 | 归还成功后样本指针即失效，不得再访问 |
| 主题未注册借出失败 | 借出/发布/归还均要求主题先经 `create_pub_topic` 注册（`loan [<t>] failed on node [<n>]`） |

## 延伸阅读

- 借出机制与绑定差异告知（契约视角）：[../features/loan-zero-copy.md](../features/loan-zero-copy.md)
- IDL 类型工程与 loan 支持：[idl-type-install.md](./idl-type-install.md)

返回[手册入口](./README.md)。
