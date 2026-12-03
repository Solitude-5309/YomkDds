# =============================================================================
# MC1：服务层契约测试（DDS-free）
# 目的：白盒经 testInvoke()（服务器公开路由）验证 YomkDdsHandler 8 端点的输入校验与错误码契约，
#       全程不创建任何 DDS participant（解包守卫/节点不存在均在触达 DDS 前早退）。
# =============================================================================
add_executable(TestYomkDdsHandlerContract TestYomkDdsHandlerContract.cpp)
target_link_libraries(TestYomkDdsHandlerContract PRIVATE yomkdds_under_test)

# 注册到 CTest；LSAN/TSAN 抑制文件经环境变量注入（各自仅在 asan/tsan 模式生效，其它模式无副作用）
add_test(NAME TestYomkDdsHandlerContract COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsHandlerContract>)
set_tests_properties(TestYomkDdsHandlerContract PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC2：真实 DDS 节点生命周期 + 边界值（创建真实 participant，退出前显式销毁）
# 覆盖 MC1 豁免的 createNode 成功/重名、deleteNode 成功+析构清理，及 domainId/nodeName
# 边界与 setDomainId 重复设置守卫（Part B 直接单测，服务层不可达）。
# =============================================================================
add_executable(TestYomkDdsNodeLifecycle TestYomkDdsNodeLifecycle.cpp)
# 闭环 4 Part F 连通性：spawn 项目自带 discovery server（路径编译期注入，避免依赖工作目录）
target_link_libraries(TestYomkDdsNodeLifecycle PRIVATE yomkdds_under_test std_msgs)
target_compile_definitions(TestYomkDdsNodeLifecycle PRIVATE
    TEST_FASTDDS_DISCOVERY_BIN="${THIRD_PARTY_DIR}/Fast-DDS-3.6.1/install/bin/fastdds")

add_test(NAME TestYomkDdsNodeLifecycle COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsNodeLifecycle>)
set_tests_properties(TestYomkDdsNodeLifecycle PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# 闭环 4：/load_cfg 端点生命周期（XML 配置通道服务层可达面）
# load_cfg 五态（合法/不存在/空文件/非法 rc 回显/重复 load 整体替换）+ xmlCache() 白盒读回
# + 时序语义（load 前 create 现状零改动 / load 后 create 合成链不阻断）+ 非法 serverLocator 回显。
# QoS 字段级读回（按名/默认档/回退）、直配端到端、双通道合并与连通性在 NodeLifecycle（白盒）。
# =============================================================================
add_executable(TestYomkDdsHandlerLifecycle TestYomkDdsHandlerLifecycle.cpp)
target_link_libraries(TestYomkDdsHandlerLifecycle PRIVATE yomkdds_under_test)

add_test(NAME TestYomkDdsHandlerLifecycle COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsHandlerLifecycle>)
set_tests_properties(TestYomkDdsHandlerLifecycle PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC3：主题注册 + 端到端发布订阅（真实 DDS + std_msgs 真实类型指针）
# 首次功能触达 registerPubTopic/registerSubTopic/getOrCreateTopic/publish/on_data_available
# 与 F1 SubResGuard 所在的 registerSubTopic happy-path；首次引入 std_msgs 依赖。
# =============================================================================
add_executable(TestYomkDdsTopic TestYomkDdsTopic.cpp)
target_link_libraries(TestYomkDdsTopic PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestYomkDdsTopic COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsTopic>)
set_tests_properties(TestYomkDdsTopic PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# 闭环 6：set_name 类型名直改匹配矩阵（真实 DDS 端到端，域 205 与既有测试错开）
# S1 对称改名正验证（端到端收流 + topicInfo 新名读回）/ S2 不对称隔离负验证（类型名
# 不同即隔离收 0）/ S3 typename 探针（库日志观察窗，断言从宽，[OBSERVE] 固化）。
# =============================================================================
add_executable(TestYomkDdsSetNaming TestYomkDdsSetNaming.cpp)
target_link_libraries(TestYomkDdsSetNaming PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestYomkDdsSetNaming COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsSetNaming>)
set_tests_properties(TestYomkDdsSetNaming PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC4：loan 借出/归还（plain 类型免序列化路径）
# 白盒验证 loan/discardLoan 的 plain(MInt32) 借出成功、非 plain(MString) 回退、
# loan→池内填值→publish 免序列化端到端、discard 归还与守卫；loan sample 为 writer 池借出。
# =============================================================================
add_executable(TestYomkDdsLoan TestYomkDdsLoan.cpp)
target_link_libraries(TestYomkDdsLoan PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestYomkDdsLoan COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsLoan>)
set_tests_properties(TestYomkDdsLoan PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC5：主题/类型分支深化 + 多类型边界 payload 端到端
# 补齐 registerPubTopic 侧类型冲突(FastDDSNode.cpp L215)、getOrCreateTopic 复用从 pub 侧
# 进入(L183)，并系统验证 6 类型(MFloat32/64/MInt64/MBool/MString/MByteArray)边界特殊值
# (NaN/±Inf/整数极值/空超长串/空大 sequence)经 publish 端到端的透传健壮性与数据完整回环。
# =============================================================================
add_executable(TestYomkDdsTypes TestYomkDdsTypes.cpp)
target_link_libraries(TestYomkDdsTypes PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestYomkDdsTypes COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsTypes>)
set_tests_properties(TestYomkDdsTypes PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC6：并发安全 + TSan 基线（多线程 invoke 锁正确性 / 并发收发 / teardown 竞态）
# 从多线程并发驱动 testInvoke()，实证双层锁(service mtx_ + node mtx_)正确性、通用 take() reader
# 回调路径并发下数据完整性、delete_node 与活跃回调 teardown 竞态安全；off/asan/tsan 三模式验证。
# =============================================================================
add_executable(TestYomkDdsConcurrency TestYomkDdsConcurrency.cpp)
target_link_libraries(TestYomkDdsConcurrency PRIVATE yomkdds_under_test std_msgs)

add_test(NAME TestYomkDdsConcurrency COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsConcurrency>)
set_tests_properties(TestYomkDdsConcurrency PROPERTIES
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC7-S：单线程压力/soak（node 生命周期 churn / 持续 publish+loan / 实体增长完整回收）
# 资源采样器（Linux /proc VmRSS/Threads/fd）量化负载前后基线，实证无泄漏/池不耗尽/吞吐稳定/句柄稳定。
# LABELS stress：快反馈套件经 `ctest -LE stress` 排除；压力套件 `ctest -L stress` 选中。
# 旋钮 STRESS_ITERS/STRESS_CYCLES（父 CACHE 选项）经 compile definitions 注入；TIMEOUT 放宽兜底 asan 10 万级。
# =============================================================================
add_executable(TestYomkDdsStressSerial TestYomkDdsStressSerial.cpp)
target_link_libraries(TestYomkDdsStressSerial PRIVATE yomkdds_under_test std_msgs)
target_compile_definitions(TestYomkDdsStressSerial PRIVATE
    STRESS_ITERS=${STRESS_ITERS} STRESS_CYCLES=${STRESS_CYCLES})

add_test(NAME TestYomkDdsStressSerial COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsStressSerial>)
set_tests_properties(TestYomkDdsStressSerial PROPERTIES
    LABELS stress
    TIMEOUT 1800
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)

# =============================================================================
# MC7-C：多线程高量压力/soak（并发 publish/loan / 并发 node churn / 并发 pub-sub 活跃回调）
# N=4 线程（nproc=2 适度超订）并发驱动 + 资源采样器，实证并发负载下池不耗尽/teardown 完整回收/
# 通用 take() reader 高量无撕裂/句柄稳定；与 serial 独立进程隔离。LABELS stress（同上）。
# =============================================================================
add_executable(TestYomkDdsStressConcurrent TestYomkDdsStressConcurrent.cpp)
target_link_libraries(TestYomkDdsStressConcurrent PRIVATE yomkdds_under_test std_msgs)
target_compile_definitions(TestYomkDdsStressConcurrent PRIVATE
    STRESS_ITERS=${STRESS_ITERS} STRESS_CYCLES=${STRESS_CYCLES})

add_test(NAME TestYomkDdsStressConcurrent COMMAND ${YOMKDDS_TEST_LAUNCHER} $<TARGET_FILE:TestYomkDdsStressConcurrent>)
set_tests_properties(TestYomkDdsStressConcurrent PROPERTIES
    LABELS stress
    TIMEOUT 1800
    ENVIRONMENT "LSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/lsan.supp:print_suppressions=0;TSAN_OPTIONS=suppressions=${CMAKE_SOURCE_DIR}/harness/tsan.supp:print_suppressions=0"
)
