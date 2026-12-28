# 45 · InputDispatcher、ANR 与 SurfaceFlinger：三个时钟

← [14 Service、BroadcastReceiver、ContentProvider：谁在主线程](14-components.md) · [内容目录](../CONTENTS.md) · [15 RealCall 与 Dispatcher：第六个请求去哪了](15-real-call.md) →

> **本课目标**：用输入确认、调度和呈现证据拆解一次卡顿。在仓库根目录运行 `python3 tools/study.py show 45` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

点了按钮很久才变色，是否一定是输入 ANR？先画三只钟：输入被确认、应用产出帧、合成端呈现。它们有关联，却不是同一个完成信号。

> **源码范围**：Android 17 QPR2 · frameworks/native、Android 17 QPR2 · frameworks/base。

## 先走调用链

```text
输入侧：InputDispatcher 投递 → 连接 waitQueue → 应用分发与完成通知 → 按 seq 移除
超时侧：processAnrsLocked → 超时连接 onAnrLocked → 上报；无焦点窗口另有分支
像素侧：应用 traversal 与渲染提交 ⇢ SurfaceFlinger.commit → composite → CompositionEngine.present
```

```mermaid
sequenceDiagram
    participant A as 输入服务
    participant B as 应用窗口
    participant C as 主线程
    participant D as 渲染线程
    participant E as SurfaceFlinger
    participant F as 显示链
    A->>B: 投递输入，追踪 seq
    B->>C: 分发触摸
    C-->>A: 完成确认
    C->>D: 提交绘制
    D->>E: 可供合成的帧
    E->>F: present
```

## 对着源码推演

**源码 · android17-qpr2-release @ 593e3052380a**　`native!services/inputflinger/dispatcher/InputDispatcher.cpp:7058-7065`

```cpp
// 导读：按连接内的 seq 匹配，移出等待队列并删除相应的超时记录。handled 的值不等于是否确认。
auto entryIt = std::find_if(connection->waitQueue.begin(), connection->waitQueue.end(),
                            [seq](auto& e) { return e->seq == seq; });
if (entryIt != connection->waitQueue.end()) {
    std::unique_ptr<DispatchEntry> dispatchEntry = std::move(*entryIt);
    connection->waitQueue.erase(entryIt);

    const sp<IBinder>& connectionToken = connection->getToken();
    mAnrTracker.erase(dispatchEntry->timeoutTime, connectionToken);
```

第 13 课的 `onTouchEvent=false` 说明没有消费该输入，不意味着客户端永远不回复分发过程。若应用消息已在队列但迟迟不能执行、同步 Binder 阻塞或主线程做大计算，确认会拖延；另一类问题是系统找不到合适的聚焦窗口，不能按同一条 waitQueue 强套。

**源码 · android17-qpr2-release @ 593e3052380a**　`native!services/inputflinger/dispatcher/InputDispatcher.cpp:1256-1260`

```cpp
// 导读：这是已找到超时连接的分支，置为不响应并上报，不是所有类型 ANR 的唯一来源。
connection->responsive = false;
// Stop waking up for this unresponsive connection
mAnrTracker.eraseToken(connection->getToken());
onAnrLocked(connection);
return LLONG_MIN;
```

**源码 · android17-qpr2-release @ 593e3052380a**　`native!services/surfaceflinger/SurfaceFlinger.cpp:3760-3766`

```cpp
// 导读：合成侧提交工作。present 调用位置不是屏幕完成扫描显示的时间证明，还要看下游和 fence。
    offloadedCompositionFuture =
            offloadGpuCompositedDisplays(std::move(*optionalOffloadedRefreshArgs));
}

mCompositionEngine->present(refreshArgs);

finalizeReadback(refreshArgs.outputs);
```

假设输入在 0 到达、12 ms 确认，应用 85 ms 才提交新帧，120 ms 实际呈现。即使手感很慢，也不能据此认定输入没有确认。反过来，系统动画可能仍流畅，目标窗口却因主线程卡死无法回应。对 Java View 和 Kotlin Compose，都要分别跟踪输入处理和可见结果。

### 没拿到焦点与消息已投递却没确认，怎样在 trace 中分流？

**源码 · android17-qpr2-release @ 593e3052380a**　`native!services/inputflinger/dispatcher/InputDispatcher.cpp:1228-1244`

```cpp
// 导读：同时维护“没有目标焦点窗口”的截止和已有连接的最早超时。先判断到期分支，再取下一次检查的较早值。
if (mNoFocusedWindowAnrState.has_value()) {
    if (currentTime >= mNoFocusedWindowAnrState->timeoutEndTime) {
        processNoFocusedWindowAnrLocked();
        resetNoFocusedWindowTimeoutLocked();
        return LLONG_MIN;
    } else {
        // Keep waiting. We will drop the event when mNoFocusedWindowAnrState->timeoutEndTime
        // comes.
        nextAnrCheck = mNoFocusedWindowAnrState->timeoutEndTime;
    }
}

// Check if any connection ANRs are due
nextAnrCheck = std::min(nextAnrCheck, mAnrTracker.firstTimeout());
if (currentTime < nextAnrCheck) { // most likely scenario
    return nextAnrCheck;          // everything is normal. Let's check again at nextAnrCheck
}
```

假设两个独立监视条件均有效，无焦点截止 500、连接最早截止 420，当前时刻 400，单位一致。调度器下次应先在 420 检查；若该连接在 410 正常确认，下一次再计算就不该沿用旧的 420。若只有无焦点条件一直有效，走到相应分支时可能压根没有你想找的那条 View 点击回调。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/am/AnrHelper.java:228-234`

```java
// 导读：Java 报告处理又有自己的身份检查。处理记录时 PID 已变化，可以跳过迟到的报告。这不是上面 native 超时判断的同一个函数。
final int currentPid = r.mApp.mPid;
if (currentPid != r.mPid) {
    // The process may have restarted or died.
    Slog.i(TAG, "Skip ANR with mismatched pid=" + r.mPid + ", current pid="
            + currentPid);
    continue;
}
```

采集时先按事件类型和目标窗口确认是否真的投递，再查等待中的 seq、应用线程可运行时间和回调耗时。把报告生成时间与触发时间分开；屏幕动画还在跑并不证明这个具体输入连接按时确认。这里的 420 和 500 是推演输入，不是 Android 的固定超时常量。

## 设计模式与取舍

序列号匹配解决异步完成归属，图形流水线把不同阶段并行化。吞吐提升不代表每个交互的端到端延迟都短。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 确认输入与呈现像素分开。 |
| OCP | 不同 UI 体系可以共用系统输入协议。 |
| LSP | 自定义分发必须正确结束处理。 |
| ISP | 业务只需交互和呈现标记，不读连接表。 |
| DIP | 指标依赖统一时钟与 trace ID。 |
| LoD | 不能用单一 onDraw 日志替代跨层证据。 |

## 易混点与验证

- **卡顿与 ANR**：不流畅的阈值与系统判定无响应的机制不同。
- **GPU 与主线程**：主线程有空不证明渲染没有排队。
- **验证**：用 Perfetto 的 Input、FrameTimeline、sched 和业务 trace 对齐两次复现，一次在点击后做慢业务，一次只增加绘制成本；核对是不是同一段变长。

[闭卷练习 45](../exercises/45-input-anr.md) · ← [14 Service、BroadcastReceiver、ContentProvider：谁在主线程](14-components.md) · [内容目录](../CONTENTS.md) · [15 RealCall 与 Dispatcher：第六个请求去哪了](15-real-call.md) →
