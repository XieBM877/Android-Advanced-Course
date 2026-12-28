# 45 · InputDispatcher、ANR 与 SurfaceFlinger：三个时钟

← [14 Service、BroadcastReceiver、ContentProvider：谁在主线程](14-components.md) · [内容目录](../CONTENTS.md) · [15 RealCall 与 Dispatcher：第六个请求去哪了](15-real-call.md) →

> **本课目标**：用输入确认、调度和呈现证据拆解一次卡顿。在仓库根目录运行 `python3 tools/study.py show 45` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

点了按钮很久才变色，是否一定是输入 ANR？先画三只钟：输入被确认、应用产出帧、合成端呈现。它们有关联，却不是同一个完成信号。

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
