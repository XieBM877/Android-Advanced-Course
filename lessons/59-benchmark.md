# 59 · Macrobenchmark、Perfetto 与内存：优化怎么验收

← [55 Navigation 3、WindowManager 与多窗口](55-nav3.md) · [内容目录](../CONTENTS.md) · [60 CameraX：生命周期和硬件资源租约](60-camera.md) →

> **本课目标**：把启动分位数、掉帧、堆保留和 GC 关联成可复现实验。在仓库根目录运行 `python3 tools/study.py show 59` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

“我这台手机启动快了 100 ms”不足以批准上线。先写一个能被推翻的假设：把非关键初始化移出首屏后，同一设备组冷启动 p95 降低，同时首次点击、内存和错误率没有不可接受的退化。

> **源码范围**：Benchmark Macro 1.3.4、Android SDK 35 rev 1。性能采样与引用队列按不同问题读，不是同一调用栈。

## 先走调用链

```text
Macrobenchmark → 校验配置 → 编译准备 → 按启动模式 setup 与 measure → 汇总多轮结果
Perfetto → 对齐进程、调度、业务段和帧 → 提出归因 → 改一处再复测
内存分支：对象离开 owner → 排除正常保留 → ReferenceQueue 信号与堆引用路径交叉验证
```

```mermaid
sequenceDiagram
    participant A as 测试器
    participant B as 目标应用
    participant C as Trace
    participant D as 分析者
    participant E as 实验组
    A->>B: 固定编译与启动模式
    A->>B: 重复运行相同操作
    B->>C: 关键区间与帧标记
    C-->>D: 追长尾样本
    D->>E: 仅改变一个因素
    E-->>D: 对照性能与守护指标
```

## 对着源码推演

**源码 · benchmark-macro:1.3.4**　`bm!androidx/benchmark/macro/Macrobenchmark.kt:251-257`

```kotlin
// 导读：编译准备阶段也可能执行 setup 和测量动作；不能把所有日志都当作正式采样轮次。
scope.killProcess()

inMemoryTrace("compile $packageName") {
    compilationMode.resetAndCompile(scope) {
        setupBlock(scope)
        measureBlock(scope)
    }
```

**源码 · benchmark-macro:1.3.4**　`bm!androidx/benchmark/macro/Macrobenchmark.kt:412-423`

```kotlin
// 导读：COLD 有明确准备步骤。应用进程冷、文件缓存冷、首次安装和没有编译配置不是同一条件。
setupBlock = {
    if (startupMode == StartupMode.COLD) {
        // Run setup before killing process
        setupBlock(this)

        // Shader caches are stored in the code cache directory. Make sure that
        // they are cleared every iteration. Must be done before kill, since on user builds
        // this broadcasts to the target app
        dropShaderCache()

        // Kill - code below must not wake process!
        killProcess()
```

先定义指标边界：TTID 看第一帧，TTFD 对应应用何时报告可用。若把 `reportFullyDrawn` 调早，数字变好却无法操作，这叫测量定义漂移。固定构建、设备/API、编译模式、数据集、温控与网络；基线和实验交错运行，保留原始样本和失败轮。10 次测量的 p99 几乎只看最慢样本，不足以描述稳定尾部。不要拿不同设备的平均值相互抵消。

**排障路径**：选择慢样本，先看主线程 Running、Runnable 还是睡眠。Running 查 CPU 热点与分配；Runnable 查争抢；阻塞查锁、IPC、I/O。再看 RenderThread 和实际呈现。若 heap 升高，分开看短命分配导致频繁 GC 和旧 owner 长期被保留；两者处理方式不同。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/lang/ref/ReferenceQueue.java:143-156`

```java
// 导读：队列负责交付已经入队的引用，不负责强制下一次 GC。poll 读不到不能推出对象一定泄漏。
private Reference<? extends T> reallyPollLocked() {
    if (head != null) {
        Reference<? extends T> r = head;
        if (head == tail) {
            tail = null;
            head = null;
        } else {
            head = head.queueNext;
        }

        // Update queueNext to indicate that the reference has been
        // enqueued, but is now removed from the queue.
        r.queueNext = sQueueNextUnenqueued;
        return r;
```

跟踪已销毁 View 时，保留带标签的弱引用对象而非强持有 View；在合理观察窗口后检查仍存活的实例，再看 heap dump 到 GC root 路径。排除配置保留、转场或调试工具持有。Java 匿名内部类与 Kotlin 闭包都可能造成 `长寿命对象 → listener → 旧 View`。别把单次显式 GC 当证明。

### 脚本写了十轮，日志却出现十一次甚至更多，应该删掉哪条？

**源码 · benchmark-macro:1.3.4**　`bm!androidx/benchmark/macro/Macrobenchmark.kt:282-298`

```kotlin
// 导读：开启方法跟踪时可额外跑一个 phase，iterations 为 1，使用单独的 profiler 且 metrics 为空。它仍可执行相同的操作块。
if (requestMethodTracing) {
    outputs +=
        runPhase(
            uniqueName = uniqueName,
            packageName = packageName,
            macrobenchmarkPackageName = macrobenchPackageName,
            // We should open up an API to control the number of iterations here.
            // Run profiling for 1 additional iteration.
            iterations = 1,
            startupMode = startupModeMetricHint,
            scope = scope,
            profiler = MethodTracingProfiler(scope),
            metrics = emptyList(), // Nothing to measure
            perfettoConfig = perfettoConfig,
            perfettoSdkConfig = perfettoSdkConfig,
            setupBlock = setupBlock,
            measureBlock = measureBlock
```

第一个来源是编译准备阶段可能调用操作，第二个来源是正式测量，第三个来源才是可选的额外方法跟踪。故不能无条件“去掉第一条”或把所有业务日志平均。按 phase、iteration、目标进程启动序号关联 trace 与正式指标，再标记未成功完成的轮次。

教学样本：十次正式启动耗时为 `410,420,420,425,430,430,435,440,460,900 ms`。若采用 nearest-rank，p95 取第 `ceil(10×0.95)=10` 个，即 900 ms。改插值方法会有不同数值；这里不是声称 Benchmark 默认采用这一计算方法。900 可能是实际慢启动，不应为了平均值好看就剔除。另一次带跟踪的 1300 ms 则属于不同采集条件，应该单独看栈，不并入这组样本。

## 设计模式与取舍

受控实验和引用队列观察分别回答性能变化与对象寿命。代价是仪器本身会改变时序；用低干扰指标选样，再用详细 trace 解释。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 测量定义与优化实现解耦。 |
| OCP | 新增指标不改变目标业务路径。 |
| LSP | 基线与实验必须使用相同的完成定义。 |
| ISP | 采集最少必要标识，不含用户隐私。 |
| DIP | 对照依赖固定场景和稳定数据源。 |
| LoD | 不靠单个私有计数器判定体验。 |

## 易混点与验证

- **分配与泄漏**：短命对象也会造成 GC 压力；长期保留需查强引用链。
- **时间相关与因果**：GC 和慢帧重叠不等于它贡献了全部延迟。
- **验证**：用发布等价、允许 profile 的构建。基线与实验各保存版本、样本数、分布、慢样本 trace、内存上界和回滚条件；本课没有虚构真机跑分。

[闭卷练习 59](../exercises/59-benchmark.md) · ← [55 Navigation 3、WindowManager 与多窗口](55-nav3.md) · [内容目录](../CONTENTS.md) · [60 CameraX：生命周期和硬件资源租约](60-camera.md) →
