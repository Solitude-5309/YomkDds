# =============================================================================
# FastDDSBagNode：bag 录制节点两层测试
# 启动校验用例（DDS-free 直测节点：无端点主题拒绝 + 混合清单整体报错且不落盘）+
# 录制收尾用例（真实 DDS：MString 发布者制造流量 → startRecord → yomk::ctrl::g_bagRecordStop.stop() 收尾 →
# bag 目录 bag_0.mcap + metadata.json 落盘与 mcap 读回断言）。链接 std_msgs 仅为
# 发布端构造真实流量，被测对象本身零 msg 依赖（透传原始 CDR 字节）。
# =============================================================================
add_executable(TestFastDDSBagNodeValidation TestFastDDSBagNodeValidation.cpp)
target_link_libraries(TestFastDDSBagNodeValidation PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestFastDDSBagNodeValidation COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodeValidation>)
set_tests_properties(TestFastDDSBagNodeValidation PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

add_executable(TestFastDDSBagNodeRecord TestFastDDSBagNodeRecord.cpp)
target_link_libraries(TestFastDDSBagNodeRecord PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestFastDDSBagNodeRecord COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodeRecord>)
set_tests_properties(TestFastDDSBagNodeRecord PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# bag info 用例：手写 metadata.json 临时目录直测静态函数 bagInfo（结构化字段断言 +
# 失败路径契约，DDS-free 无需域号），循 Validation 先例
add_executable(TestFastDDSBagNodeInfo TestFastDDSBagNodeInfo.cpp)
target_link_libraries(TestFastDDSBagNodeInfo PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestFastDDSBagNodeInfo COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodeInfo>)
set_tests_properties(TestFastDDSBagNodeInfo PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# bag reindex 用例：McapWriter 造真实分片临时目录直测静态函数 bagReindex（编号序收集/
# 多分片合并/全字段断言/覆盖重建/无 summary 回退扫描 + 失败路径契约，DDS-free 无需域号），
# 循 Info 先例；MCAP_IMPLEMENTATION 单译元在被测库内，测试仅声明头链接实现
add_executable(TestFastDDSBagNodeReindex TestFastDDSBagNodeReindex.cpp)
target_link_libraries(TestFastDDSBagNodeReindex PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestFastDDSBagNodeReindex COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodeReindex>)
set_tests_properties(TestFastDDSBagNodeReindex PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# bag convert 用例：McapWriter 造真实分片临时目录直测静态函数 bagConvert（配置解析/
# 主题展开/时段裁剪/输出分片滚动/多输入归并/旧格式拒转 + 失败路径契约，DDS-free 无需
# 域号），循 Reindex 先例；MCAP_IMPLEMENTATION 单译元在被测库内，测试仅声明头链接实现
add_executable(TestFastDDSBagNodeConvert TestFastDDSBagNodeConvert.cpp)
target_link_libraries(TestFastDDSBagNodeConvert PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestFastDDSBagNodeConvert COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodeConvert>)
set_tests_properties(TestFastDDSBagNodeConvert PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# bag play 用例：McapWriter 造真实分片 bag（手写 metadata.json，写侧同款落盘形态）+
# 直连 FastDDS 透传订阅端对账（预扫校验/时间轴回放/QoS 快照恢复/Ctrl+C 停止/多分片守恒，
# 真实 DDS），循 Record 先例；bag 为构造产物（无远端发布端），订阅端透传只计数——
# 无需链接 std_msgs
add_executable(TestFastDDSBagNodePlay TestFastDDSBagNodePlay.cpp)
target_link_libraries(TestFastDDSBagNodePlay PRIVATE yomkdds_under_test)

add_test(NAME TestFastDDSBagNodePlay COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestFastDDSBagNodePlay>)
set_tests_properties(TestFastDDSBagNodePlay PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)
