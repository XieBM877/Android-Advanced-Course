# 15 · RealCall 与 Dispatcher：第六个请求去哪了

← [45 InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](45-input-anr.md) · [内容目录](../CONTENTS.md) · [16 Interceptor：为什么请求与响应的日志是反序](16-interceptors.md) →

> **本课目标**：把 03 的线程池和 OkHttp 自己的准入名额分开。在仓库根目录运行 `python3 tools/study.py show 15` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

同一域名同时发六个小请求，服务端却只看见五个。先问它们是不是共用一个 Dispatcher、是不是普通异步 HTTP 调用、前五个回调是否都没返回。不要一上来就改连接池。

> **源码范围**：OkHttp 4.10.0。默认值和错误路径均按 4.10.0，区别于第 50 课的 5.x。

## 先走调用链

```text
调用方：OkHttpClient.newCall → RealCall；execute → 当前线程走拦截器 → 返回 Response
调用方：enqueue → Dispatcher.enqueue → readyAsyncCalls → promoteAndExecute → executeOn
默认执行器 worker：AsyncCall.run → 拦截器链 → onResponse 或 onFailure → finally finished → 再晋升
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as Dispatcher
    participant C as 等待队列
    participant D as 旧回调
    participant E as 执行器
    participant F as 业务回调
    A->>B: enqueue 第六个同主机调用
    B->>C: 该主机已满先排队
    D-->>B: finally 归还名额
    B->>E: 晋升符合条件的调用
    E->>F: 链返回后通知
```

## 对着源码推演

如果业务入口是 Retrofit，这里已经在下游。先读完 15–18 课，再回 [46 · Retrofit 代理](46-retrofit.md)、[47 · 工厂与响应](47-retrofit-call.md)、[48 · suspend](48-retrofit-suspend.md)。第 50 课另用 5.x 对照连接规划，不把不同版本的内部类拼成一条栈。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:147-157`

```kotlin
// 导读：原子门闩先把 false 改为 true。同步路径登记后直接进链，finally 只终结调度记账。
override fun execute(): Response {
  check(executed.compareAndSet(false, true)) { "Already Executed" }

  timeout.enter()
  callStart()
  try {
    client.dispatcher.executed(this)
    return getResponseWithInterceptorChain()
  } finally {
    client.dispatcher.finished(this)
  }
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:160-165`

```kotlin
// 导读：异步入口共享同一门闩，不能先 enqueue 再对同一个 Call execute。
override fun enqueue(responseCallback: Callback) {
  check(executed.compareAndSet(false, true)) { "Already Executed" }

  callStart()
  client.dispatcher.enqueue(AsyncCall(responseCallback))
}
```

`Request` 描述想做什么，`Call` 是这一次执行的状态。相同请求再发要构造新 Call 或 clone，并单独确认 body 能否重放。同步 execute 不使用下面的异步晋升名额；它仍可能因网络、连接、服务端资源而等待。在 Kotlin 中写进 `suspend fun` 并不会自动把同步调用移出主线程。

**源码 · okhttp:4.10.0**　`ok!okhttp3/Dispatcher.kt:167-178`

```kotlin
// 导读：全局额度耗尽用 break；单一主机满用 continue，让队尾其他主机仍有机会。
val i = readyAsyncCalls.iterator()
while (i.hasNext()) {
  val asyncCall = i.next()

  if (runningAsyncCalls.size >= this.maxRequests) break // Max capacity.
  if (asyncCall.callsPerHost.get() >= this.maxRequestsPerHost) continue // Host max capacity.

  i.remove()
  asyncCall.callsPerHost.incrementAndGet()
  executableCalls.add(asyncCall)
  runningAsyncCalls.add(asyncCall)
}
```

4.10.0 的 `Dispatcher.kt:46,65` 默认值分别为 64、5，作用域是这个 Dispatcher 的普通异步请求。第六个同 host 的请求留在 ready，另一个 host 可先行。这里按 host 计，不是按 IP、连接或端口计；WebSocket 有单独的计数处理。先在同步区内移队、记账，再到锁外把临时列表交给 executor，避免把外部代码带进关键区。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:516-526`

```kotlin
// 导读：进入 onResponse 前先置位。回调本身抛 IOException 不会再通知同一调用一次 onFailure。
try {
  val response = getResponseWithInterceptorChain()
  signalledCallback = true
  responseCallback.onResponse(this@RealCall, response)
} catch (e: IOException) {
  if (signalledCallback) {
    // Do not signal the callback twice!
    Platform.get().log("Callback failure for ${toLoggableString()}", Platform.INFO, e)
  } else {
    responseCallback.onFailure(this@RealCall, e)
  }
```

`AsyncCall.run` 的 finally 在 `RealCall.kt:535–537` 归还调度名额。如果 onResponse 里做 2 秒解析，名额也多占约 2 秒；反过来，把未关闭的 Response 转交别处，回调虽已结束，连接资源仍可能被占着。第 18 课专门追这第二本账。

### ready 已经移到 running，为什么一个字节都没发？

先算名额。假设所有调用都是普通 HTTP，全局上限 3、每 host 上限 1。A1 与 B1 正运行，队列是 A2、C1。晋升循环跳过 A2 选择 C1，此时 `running=3`，但 C1 还没有交给执行器。

**源码 · okhttp:4.10.0**　`ok!okhttp3/Dispatcher.kt:115-125`

```kotlin
// 导读：这里把同一 host 的异步任务关联到同一个计数器。不是每个 AsyncCall 都从自己的零开始算。
synchronized(this) {
  readyAsyncCalls.add(call)

  // Mutate the AsyncCall so that it shares the AtomicInteger of an existing running call to
  // the same host.
  if (!call.call.forWebSocket) {
    val existingCall = findExistingCallWithHost(call.host)
    if (existingCall != null) call.reuseCallsPerHostFrom(existingCall)
  }
}
promoteAndExecute()
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:496-509`

```kotlin
// 导读：execute 抛拒绝异常时不会进入 AsyncCall.run；当前提交者所在的线程直接调用 onFailure，finally 负责回收名额。
var success = false
try {
  executorService.execute(this)
  success = true
} catch (e: RejectedExecutionException) {
  val ioException = InterruptedIOException("executor rejected")
  ioException.initCause(e)
  noMoreExchanges(ioException)
  responseCallback.onFailure(this@RealCall, ioException)
} finally {
  if (!success) {
    client.dispatcher.finished(this) // This call is no longer running!
  }
}
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/Dispatcher.kt:196-199`

```kotlin
// 导读：先减同主机计数，再从 running 集合移除并尝试晋升。只做其中一项都会留下假占用。
internal fun finished(call: AsyncCall) {
  call.callsPerHost.decrementAndGet()
  finished(runningAsyncCalls, call)
}
```

如果 C1 此时被拒绝，回调可能在 `enqueue` 调用线程内发生，甚至早于 enqueue 返回；若是在前一任务的 finished 中触发晋升，提交者也可能是那条 worker。**异步传输的通常回调路径不是全部错误路径的线程承诺。** `runningCallsCount` 还可能含同步调用，不能直接拿它与 maxRequests 比较判断异步限额是否失效。

验证时注入一个已 shutdown 的独立执行器，记录 enqueue 前后与 onFailure 的线程、异常和最后的 running 数；不要关闭生产共享池。见 [本地实验](../labs/KotlinLab.kt)。

## 设计模式与取舍

RealCall 是一次性 Command，Dispatcher 是准入协调者，Callback 是完成通知。多一层队列提供全局和每主机限制，但也多一个需要监测的排队点。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 把准入、协议处理、业务解析分开。 |
| OCP | 可配置执行器和拦截器而不改调用入口。 |
| LSP | 替换 Call 实现时要保留一次性和取消语义。 |
| ISP | 只需建请求的层可依赖 Call.Factory。 |
| DIP | 向仓库注入工厂，测试可返回受控响应。 |
| LoD | 页面只接收业务数据，不接触队列内部计数器。 |

## 易混点与验证

- **HTTP 失败与 I/O 失败**：得到 HTTP 500 仍有 Response，要看状态并关闭；没有正常取得响应的传输错误通常走 onFailure。
- **running 与正在传字节**：已晋升、等待 executor 或正在回调都有可能算 running，计数还包含独立登记的同步调用。
- **验证**：用 JVM 实验的无网络短路拦截器设置单 host 上限 1，闸门卡住第一个，数第二个是否在 queued。不要用外网延迟做断言。

[闭卷练习 15](../exercises/15-real-call.md) · ← [45 InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](45-input-anr.md) · [内容目录](../CONTENTS.md) · [16 Interceptor：为什么请求与响应的日志是反序](16-interceptors.md) →
