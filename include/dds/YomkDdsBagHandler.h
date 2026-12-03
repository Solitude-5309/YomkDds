#pragma once
// Maintainer notes: mcap bag record/replay service; FastDDSBagNode writes raw
// CDR bytes straight to mcap (schema_id=0, no-schema channels) and replays by
// rebuilding pass-through writers on the recorded timeline — no message type
// dependency. Single bag node per process; start_record/start_play block the calling
// thread under mtx_, so long-running stops rely on the yomk::ctrl::dds flags (YomkDdsCtrlFlag.h).
#include <yomk/server/YomkServerApi.h>
#include <yomk/log/YomkLoggerApi.h>

#include "YomkDdsPayload.h"  // flat quoted include: install tree, test tree and main tree all resolve same-dir
#include "YomkDdsCtrlFlag.h"  // yomk::ctrl::dds bag 控制面标志（迁移自本头，服务头保持纯服务声明）

#include <memory>
#include <mutex>
class FastDDSBagNode;
using namespace yomk::payload;
using namespace yomk::payload::dds;

/** @brief Bag record/replay service: mcap recording, inspection, conversion and timeline replay */
// @zh: Bag 录制回放服务：mcap 录制、元信息查看、转换与按时间轴回放
class YomkDdsBagHandler : public YomkService
{
public:
    YomkDdsBagHandler(YomkServer* server);
    virtual ~YomkDdsBagHandler();
    virtual int init() override;

private:
    yomk::payload::Response getVersion(YomkConstMsgPtr pkg);
    yomk::payload::Response createNode(YomkConstMsgPtr pkg);
    yomk::payload::Response startRecord(YomkConstMsgPtr pkg);
    yomk::payload::Response deleteNode(YomkConstMsgPtr pkg);
    yomk::payload::Response getInfo(YomkConstMsgPtr pkg);
    yomk::payload::Response reindex(YomkConstMsgPtr pkg);
    yomk::payload::Response convert(YomkConstMsgPtr pkg);
    yomk::payload::Response startPlay(YomkConstMsgPtr pkg);
    yomk::payload::Response stopRecord(YomkConstMsgPtr pkg);
    yomk::payload::Response pauseRecord(YomkConstMsgPtr pkg);
    yomk::payload::Response resumeRecord(YomkConstMsgPtr pkg);
    yomk::payload::Response stopPlay(YomkConstMsgPtr pkg);
    yomk::payload::Response pausePlay(YomkConstMsgPtr pkg);
    yomk::payload::Response resumePlay(YomkConstMsgPtr pkg);
    yomk::payload::Response setPlayRate(YomkConstMsgPtr pkg);

private:
    // Single bag node: at most one per process, re-create requires delete
    // first; destructor destroys the node and all its DDS entities in the
    // node's internal order (explicit /delete_node before exit recommended)
    std::unique_ptr<FastDDSBagNode> node_;
    std::mutex mtx_;  // serializes node_ lifetime and all node entry calls
};
