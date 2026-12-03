# 功能文档：Loan 借出零拷贝发布

> **本文档覆盖范围**：Loan（借出）零拷贝发布机制——链式 `loan()` / `return_loan()` 的用法、plain 类型判定、借出→填值→发布→归还完整流程、池语义与失败回退、指针生命周期，以及订阅端自动受益的零拷贝接收。

## 功能定位

普通发布（`...node(...).topic(...).data(...).publish()` 传用户自有实例）需经中间件序列化拷贝；Loan 机制允许发布端向 writer 的样本池借出一块发送缓冲，在池内直接填值后发布，免序列化。plain 类型（如 MInt32）适用；loan 失败（非 plain 或池耗尽）时回退普通发布路径。订阅端完全透明、自动受益，适合高频 / 大负载的发布场景。

## 能力清单

| 能力 | 链式 API | URL 端点 | 说明 |
|---|---|---|---|
| 借出发送缓冲 | `yomk::dds().node(nodeName).topic(topicName).loan()` | `/YomkDdsHandler/loan` | 返回值即 `LoanSample{sample}` 池内样本指针，失败为 nullptr（判空即失败判定）；仅 plain 类型支持 |
| 归还未发布的借出缓冲 | `yomk::dds().node(nodeName).topic(topicName).sample(sample).return_loan()` | `/YomkDdsHandler/return_loan` | 归还未发布样本避免池泄漏；sample 须为 loan() 借出的指针 |
| 订阅端零拷贝接收 | —（自动，无需调用） | — | `FastDDSNode` 内部自动使用 reader loan 接收，回调接口与指针语义不变 |

返回值约定同核心通信：链式终结均返回 `yomk::payload::Response`，调用后须判 `status == yomk::payload::ResStatus::Succeeded`；链式 `loan()` 除外——返回值即借出样本指针，判空即失败判定。

## 使用方式概述

借出（loan）发布示例见 [loan-tutorial.md](../manual/loan-tutorial.md)：plain 类型（如 MInt32）可借出 writer 池内样本直接填值发布，免序列化；loan 失败（非 plain 或池耗尽）时回退普通发布路径。

```cpp
#include <yomk/server/YomkServerApi.h>
#include <yomk/log/YomkLoggerApi.h>
#include <yomk/dds/YomkDdsAPI.h>
#include <yomk/dds_idl/std_msgs.hpp>
#include <yomk/dds_idl/std_msgsPubSubTypes.hpp>
#include <chrono>
#include <thread>

using namespace yomk;

int main(int argc, char *argv[])
{
    // 1. 初始化框架并启动 YomkDds 服务
    yomk::server().init();
    yomk::server().srv<YomkDdsHandler>().create();

    // 2. 创建节点与发布主题（loan 仅支持 plain 类型：纯基础类型成员 + FINAL 可扩展性；
    //    domainId 缺省取环境变量 YOMKDDS_DDS_DOMAIN_ID）
    yomk::dds().node("node0").create();
    yomk::dds().node("node0").topic("int_topic").type(new yomk::dds_idl::std_msgs::MInt32PubSubType()).create_pub();

    // 3. 等待 DDS discovery 完成后借出发布
    std::this_thread::sleep_for(std::chrono::seconds(1));
    for (int i = 0; i < 5; ++i)
    {
        void *sample = yomk::dds().node("node0").topic("int_topic").loan();
        if (sample != nullptr)
        {
            // 直接在池内填值后发布，免序列化；write 后中间件收回指针，不可再访问
            static_cast<yomk::dds_idl::std_msgs::MInt32 *>(sample)->data(i);
            yomk::dds().node("node0").topic("int_topic").data(sample).publish();
        }
        else
        {
            // loan 失败：回退普通发布路径
            yomk::dds_idl::std_msgs::MInt32 msg;
            msg.data(i);
            yomk::dds().node("node0").topic("int_topic").data(&msg).publish();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }

    // 4. 借出后不发布时须归还缓冲（否则池泄漏）
    void *discardSample = yomk::dds().node("node0").topic("int_topic").loan();
    if (discardSample != nullptr)
    {
        yomk::dds().node("node0").topic("int_topic").sample(discardSample).return_loan();
    }

    // 5. 退出前删除节点（显式销毁 DDS 实体）
    yomk::dds().node("node0").remove();
    return 0;
}
```

标准流程拆解（借出→判空→填值→发布→归还）：

1. **借出**：`void* sample = yomk::dds().node("node0").topic("int_topic").loan();` 向该主题 writer 的样本池借出一块发送缓冲。
2. **判空**：返回值非 `nullptr` 才是借出成功；失败（非 plain 或池耗尽）走 else 分支回退普通发布路径。
3. **填值**：`static_cast<yomk::dds_idl::std_msgs::MInt32 *>(sample)->data(i)` 直接在池内填值，免序列化。
4. **发布**：`yomk::dds().node("node0").topic("int_topic").data(sample).publish()` 发布（与普通发布同一 publish() 链）；write 后中间件收回指针，不可再访问，下一条消息须重新借出。
5. **归还**：借出后决定不发布时，用 `...node("node0").topic("int_topic").sample(sample).return_loan()` 归还，避免池泄漏。

## 参数与约束

- **返回值即样本指针**：成功指向 `LoanSample{sample}` 池内样本、失败为 nullptr；调用后必须判空再使用。
- **plain 类型判定**：仅 plain 类型可借出——纯基础类型成员 + FINAL 可扩展性（如 MInt32、MFloat32）；含 string/sequence 的类型 loan 失败返回 nullptr。
- **池语义**：样本来自 writer 池；loan 失败（非 plain 或池耗尽）时自动回退普通发布路径，业务代码以判空分支承载两条路径。
- **发布路径复用**：借出样本仍经 `...data(...).publish()` 链发布，data 借用、同步写入语义不变。
- **指针生命周期**：发布端 loaned 指针 write/discard 后不可再访问；订阅端指针仅回调期间有效。
- **DISCARD_LOAN 归还对象**：仅针对「借出后未发布」的样本；已发布的样本 write 后已被中间件收回，无需归还。
- **订阅端完全透明**：`FastDDSNode` 内部自动使用 reader loan 接收（回调接口与指针语义不变，仅回调期间有效），零序列化拷贝，配合 data-sharing 跨进程零拷贝读取；零拷贝借出路径下回调指针的对齐消费契约见 [core-communication.md](./core-communication.md) 的「订阅回调与数据消费」。

## 错误与边界行为

- **loan 失败的两种情形**：非 plain 类型（含 string/sequence 的类型）/ 池耗尽——返回 nullptr，须以判空分支回退普通发布，不可假定借出必然成功。
- **未归还即池泄漏**：借出后不发布须经 `sample(...).return_loan()` 归还。
- **write 后访问指针非法**：发布后指针被中间件收回，不可再访问。
- **返回值**：`loan()` 外的链式终结均返回 `yomk::payload::Response`，须判 `status == yomk::payload::ResStatus::Succeeded`；失败可读 `msg` 获取错误信息。

## 与其他功能的关系

- 借出样本仍经 `...data(...).publish()` 链发布；节点创建、主题注册与普通发布的借用语义见 [core-communication.md](./core-communication.md)。
- 订阅端零拷贝接收的回调对齐消费（alignof≤4 直接解引用 / alignof>4 需 memcpy）见 [core-communication.md](./core-communication.md)。

## 教程链接

- [Loan 零拷贝教程](../manual/loan-tutorial.md)：完整 loan 示例走读、何时用/不用 loan、失败回退。
