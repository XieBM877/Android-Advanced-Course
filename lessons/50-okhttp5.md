# 50 · OkHttp 5 Fast Fallback 与 HTTP/2 流控

← [49 Okio、DNS 与 TLS：首字节花在哪](49-okio.md) · [内容目录](../CONTENTS.md) · [19 LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](19-lifecycle.md) →

> **本课目标**：比较连接竞速与交换重试，推导读慢对其他流的影响。在仓库根目录运行 `python3 tools/study.py show 50` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

把 OkHttp 从 4.x 换到 5.x，为什么服务端只收到一次 GET，设备上却有多次 connect？连接候选竞速不是重放业务请求。再往下，复用 HTTP/2 也不代表所有流永不相互影响。

> **源码范围**：OkHttp 5.3.2、OkHttp 4.10.0。主读 5.x 的快速回退路径，4.10.0 仅做对照。

## 先走调用链

```text
5.3.2 快速回退路径：FastFallbackExchangeFinder.find → launchTcpConnect → 等候选结果 → 取消竞争者 → connectTlsEtc
已有 HTTP/2：流写入 → FramingSink.emitFrame 检查流窗口 → Http2Connection.writeData 再检查连接窗口
```

```mermaid
sequenceDiagram
    participant A as 路由计划
    participant B as 地址甲
    participant C as 地址乙
    participant D as 连接
    participant E as 流
    A->>B: 尝试 TCP
    A->>C: 达到错峰时间仍未胜出再试
    C-->>A: TCP 先成功
    A->>B: 取消其他尝试
    A->>D: 继续 TLS 等准备
    E->>D: 既要流额度又要连接额度
```

## 对着源码推演

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/connection/FastFallbackExchangeFinder.kt:58-65`

```kotlin
// 导读：到点或没有在途候选时才启动下一项。该文件第 36 行给出本版 250 ms 的间距设置，不是每个请求强加 250 ms。
val now = taskRunner.backend.nanoTime()
var awaitTimeoutNanos = nextTcpConnectAtNanos - now
var connectResult: ConnectResult? = null
if (tcpConnectsInFlight.isEmpty() || awaitTimeoutNanos <= 0) {
  connectResult = launchTcpConnect()
  nextTcpConnectAtNanos = now + connectDelayNanos
  awaitTimeoutNanos = connectDelayNanos
}
```

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/connection/FastFallbackExchangeFinder.kt:68-82`

```kotlin
// 导读：先看 TCP 阶段结果，取消其他在途尝试后再做剩余准备；TLS 失败仍可能需要后续路径。
if (connectResult == null) {
  connectResult = awaitTcpConnect(awaitTimeoutNanos, TimeUnit.NANOSECONDS) ?: continue
}

if (connectResult.isSuccess) {
  // We have a connected TCP connection. Cancel and defer the racing connects that all lost.
  cancelInFlightConnects()

  // Finish connecting. We won't have to if the winner is from the connection pool.
  if (!connectResult.plan.isReady) {
    connectResult = connectResult.plan.connectTlsEtc()
  }

  if (connectResult.isSuccess) {
    return connectResult.plan.handleSuccess()
```

假设候选甲在 0 开始且迟迟不返回，乙在约 250 ms 开始并用 40 ms 成功。此时才继续协议准备，不是把同一份 POST 对两个服务器都发了一遍。如果甲快速失败且没有其他在途候选，可以更早尝试下一项。参照 4.10 的 `ExchangeFinder` 选中新连接后直接 connect 的路径，比较的是两个固定版本，不能推广到全部 4.x 或自定义客户端配置。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/ExchangeFinder.kt:226-233`

```kotlin
// 导读：旧版对照：这是一个候选连接的 connect 调用，不与上面的 5.x 片段拼成同一条栈。
newConnection.connect(
    connectTimeout,
    readTimeout,
    writeTimeout,
    pingIntervalMillis,
    connectionRetryEnabled,
    call,
    eventListener
```

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Stream.kt:601-607`

```kotlin
// 导读：局部流额度耗尽会等待更新，同时还需响应关闭、重置和超时。
while (writeBytesTotal >= writeBytesMaximum &&
  !finished &&
  !closed &&
  errorCode == null
) {
  waitForIo() // Wait until we receive a WINDOW_UPDATE for this stream.
}
```

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Connection.kt:315-321`

```kotlin
// 导读：连接还有一层总额度，单个流本地仍有额度也不一定能发 DATA。
while (writeBytesTotal >= writeBytesMaximum) {
  // Before blocking, confirm that the stream we're writing is still open. It's possible
  // that the stream has since been closed (such as if this write timed out.)
  if (!streams.containsKey(streamId)) {
    throw IOException("stream closed")
  }
  wait() // Wait until we receive a WINDOW_UPDATE.
```

有 12 KiB 待发，流剩 8 KiB、连接剩 3 KiB、帧限制不更小，此刻最多发 3 KiB。对端消费与窗口更新会影响后续进度。流级限制有助于隔离单个慢流；总窗口、带宽和 TCP 仍共享。一个流卡住不等于所有流必停，连接层受限时又可能多流一起等。重置一条流也不能被当成整个连接已断。

### 只给一条流增加额度，为什么连接仍然发不出去？

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Stream.kt:690-695`

```kotlin
// 导读：流自己的写入上限随 delta 更新。正增量可以唤醒等待者，但并不同时增加连接级额度。
fun addBytesToWriteWindow(delta: Long) {
  writeBytesMaximum += delta
  if (delta > 0L) {
    notifyAll()
  }
}
```

**源码 · okhttp-jvm:5.3.2**　`ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Connection.kt:189-196`

```kotlin
// 导读：反过来看接收方向：本连接累计未确认读取量达到阈值后，安排 streamId 为 0 的 WINDOW_UPDATE，通知对端增加连接级空间。
internal fun updateConnectionFlowControl(read: Long) {
  withLock {
    readBytes.update(total = read)
    val readBytesToAcknowledge = readBytes.unacknowledged
    if (readBytesToAcknowledge >= okHttpSettings.initialWindowSize / 2) {
      writeWindowUpdateLater(0, readBytesToAcknowledge)
      readBytes.update(acknowledged = readBytesToAcknowledge)
    }
```

**不要把上下两个片段当成同一个端点同一方向的连续调用。** 假设客户端向服务端上传。客户端流 S 已经有 8 KiB 可写，但本连接总额度为 0。服务端只向 S 发送流级更新后，客户端可以通过流检查，仍会在总窗口等待。等对端再发连接级更新且仍有可用配额时，这条流才可能继续。多个上传流都要竞争同一总额。

把方向倒过来看下载，读取慢可能推迟确认，但“应用暂时没读”不必然等于“立刻阻塞其他流”，中间有缓冲、已发更新与其他流消费。结合 `streamId`、两层窗口、DATA 帧和读取时间判断，不要把 `maxRequestsPerHost` 当成字节额度。

## 设计模式与取舍

竞速是延迟与额外连接尝试之间的折中；多路复用与窗口控制同时处理共享和隔离。Java 和 Kotlin 调用点不变，事件次数和时序可能变。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 路由竞速与业务重试分开统计。 |
| OCP | 隔离连接规划和协议准备。 |
| LSP | 升级不能改变业务幂等承诺。 |
| ISP | 流只申请发送额度，不掌管整条连接。 |
| DIP | 用可控网络环境验证候选策略。 |
| LoD | UI 不根据 TCP 数量推算业务请求数。 |

## 易混点与验证

- **错峰与超时**：竞速间隔不是 connectTimeout，也不是 Call 整体超时。
- **流控与并发数**：窗口限制字节，Dispatcher 限制调用，两者不是同一旋钮。
- **验证**：在受控双地址环境记录连接尝试与真实 HTTP 请求 ID；对比快失败和静默慢候选。再固定协议与流数，分别限制单流读取和连接额度。

[闭卷练习 50](../exercises/50-okhttp5.md) · ← [49 Okio、DNS 与 TLS：首字节花在哪](49-okio.md) · [内容目录](../CONTENTS.md) · [19 LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](19-lifecycle.md) →
