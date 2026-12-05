#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_ros2_interop_sub.py —— ROS2 互通判定：ROS2 pub → YomkDds sub 收
（对齐 main 分支 ros2_interop/TestRos2InteropSub 判定程序）

判定口径（与 main 逐字同款）：域 0 建节点 interop_sub + MStringPubSubType
set_name 成 ROS2 约定名（std_msgs::msg::dds_::String_）+ 订阅
rt/chatter_interop_rev（ros2_default_subscriber 底座，BEST_EFFORT
requested 对任意 offered 可匹配）→ ROS2 端发 "hello yomkdds N"
（N=1..3）→ YomkDds 收满 3 条即通过。

对跑端：本机 rclpy 三 publisher 各发 /chatter_interop_rev。话题名口径：
rmw_fastrtps 对 ROS2 语义话题名加 rt/ 前缀生成实际 DDS 话题名，YomkDds
端直接用 rt/ 形态注册（互通三要素之一，与 main 同款）。VOLATILE 不回放：
sub 先行建立（发现窗后）再发保证送达（main 同款 sleep 2）。

用法：
  python3 test/ros2_interop/test_ros2_interop_sub.py
退出码：0 = 判定通过；1 = 失败；2 = ROS2 环境不可用（rclpy/std_msgs
缺失时提示安装，不静默——对齐 main 驱动脚本口径）。
不入常规回归树：ROS2 环境非通用依赖，独立可跑（对齐 main ctest 树不含
ros2_interop、由 run_ros2_interop.sh 手动驱动的口径）。
"""

import os
import sys
import time

# 安装树导入引导：固定从 $YOMK_PREFIX_PATH（缺省 /opt/yomk）site-packages 导入
PREFIX = os.environ.get("YOMK_PREFIX_PATH", "/opt/yomk")
PY_VER = f"{sys.version_info.major}.{sys.version_info.minor}"
SITE = os.path.join(PREFIX, f"lib/python{PY_VER}/site-packages")
if SITE not in sys.path:
    sys.path.insert(0, SITE)

from yomk.server import server                         # noqa: E402
from yomk.msgs.server import ResStatus                 # noqa: E402
from yomk.msgs.dds import DDSQosProfile                # noqa: E402
from yomk.dds import YomkDdsHandler, dds               # noqa: E402
import yomk.dds_idl.std_msgs as YomkDdsStd             # noqa: E402

# ROS2 环境预检（对齐 main 驱动脚本：缺失时 exit 2 并提示安装，不静默）
try:
    import rclpy                                       # noqa: E402
    from std_msgs.msg import String as RosString       # noqa: E402
except ImportError as e:
    print(f"[FAIL] ROS2 环境不可用（import rclpy/std_msgs 失败: {e}）")
    print("       本文件验证 YomkDds 与 ROS2 的 DDS 层互通，须先安装 ROS2")
    print("       （Ubuntu 22.04 示例：sudo apt install ros-humble-desktop），")
    print("       安装后重跑：python3 test/ros2_interop/test_ros2_interop_sub.py")
    sys.exit(2)

# ROS2 约定类型名与互通话题（与 main 判定程序逐字同款）
K_ROS_TYPE_NAME = "std_msgs::msg::dds_::String_"
RT_TOPIC_REV = "rt/chatter_interop_rev"

FAILURES = []


def check(name, ok, detail=""):
    tag = "PASS" if ok else "FAIL"
    line = f"[{tag}] {name}"
    if detail:
        line += f" — {detail}"
    print(line)
    if not ok:
        FAILURES.append(name)


def main():
    rclpy.init()
    server().async_thread(1).init()
    # handler 注册：dds() builder 底层 api_request 依赖 /YomkDdsHandler 服务
    handler = YomkDdsHandler(server().instance())
    server().srv_ptr(handler).add()
    try:
        rclpy_node = rclpy.create_node("interop_pub_probe")
        pubs = []
        for i in range(3):
            pubs.append(rclpy_node.create_publisher(
                RosString, "/chatter_interop_rev", 10))

        # YomkDds sub 先行匹配（VOLATILE 不回放：先建 sub 再发保证送达，main 同款）
        r3 = dds().node("interop_sub").domain(0).create()
        check("建节点 Succeeded/ok",
              r3.status == ResStatus.Succeeded and r3.msg == "ok", str(r3))
        if r3.status != ResStatus.Succeeded:
            rclpy_node.destroy_node()
            return 1
        # 类型对象注册前 set_name 成 ROS2 约定名（与 main 同款时序）
        sub_type = YomkDdsStd.MStringPubSubType()
        sub_type.set_name(K_ROS_TYPE_NAME)
        got = []

        def _cb(m):
            if len(got) >= 3:
                return   # 收满后延迟窗内多余消息不再计数（main 同款）
            got.append(m.data())
            print(f"[RECV] {m.data()}")

        r4 = dds().node("interop_sub").topic(RT_TOPIC_REV).type(sub_type).sub_cb(
            _cb).qos(
            DDSQosProfile.ros2_default_subscriber()).create_sub()
        check("rt/chatter_interop_rev 注册 Succeeded/ok（ROS2 底座）",
              r4.status == ResStatus.Succeeded and r4.msg == "ok", str(r4))
        if r4.status != ResStatus.Succeeded:
            dds().node("interop_sub").remove()
            rclpy_node.destroy_node()
            return 1
        time.sleep(2.0)   # sub discovery 建立窗（main 同款 sleep 2）

        # 三路各发固定序号内容，直到收满 3 条（最长 30s 窗）
        m = RosString()
        for _ in range(30):
            for i in range(3):
                m.data = f"hello yomkdds {i + 1}"
                pubs[i].publish(m)
            for _ in range(10):   # 1Hz 节奏内穿插 spin
                rclpy.spin_once(rclpy_node, timeout_sec=0.1)
                if len(got) >= 3:
                    break
            if len(got) >= 3:
                break
        check("ROS2 rclpy pub → YomkDds sub 收满 3 条（类型名互通）",
              len(got) >= 3, f"收到 {len(got)} 条: {got}")
        rp = dds().node("interop_sub").remove()
        check("清理节点 Succeeded/ok",
              rp.status == ResStatus.Succeeded and rp.msg == "ok", str(rp))
        rclpy_node.destroy_node()
    finally:
        server().shutdown()
        rclpy.shutdown()

    if FAILURES:
        print(f"\n互通判定存在失败: {FAILURES}")
        return 1
    print("\n==== ROS2 pub → YomkDds sub 收判定 PASS ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
