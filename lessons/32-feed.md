# 32 · 列表页：慢请求、旋转、重试与过期响应

← [63 Car App 与 TV：为什么触摸页面不能照搬](63-car-tv.md) · [内容目录](../CONTENTS.md) · [64 资深实战：为跨进程离线搜索做架构评审](64-senior.md) →

> **本课目标**：合并 07、15、18、19、20、25、30，设计验证矩阵。在仓库根目录运行 `python3 tools/study.py show 32` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

综合故障：搜索 A 很慢，用户改搜 B，旋转一次，B 先返回、A 最后到。UI 偶尔显示 A，数据库还把 B 覆盖了。**取消减少浪费，提交条件保护正确性，二者不能互相代替。** 这是一份跨库设计演练，不是声称这些独立版本已经打成一个 APK。

> **源码范围**：kotlinx.coroutines 1.10.2、OkHttp 4.10.0、Room 2.7.2。跨库设计演练；不是来自同一个 APK 的完整栈。

## 先走调用链

```text
UI：输入变化 → owner 范围内的 ViewModel 生成 (query, revision) → Repository 发起新 Call
网络：Dispatcher ⇢ 拦截器链 → 回调内读取并关闭 body ⇢ 恢复可取消协程
写入：同一事务核对 revision 与查询分区 → 仅当前结果提交 → Room 失效 → 查询 Flow
展示：当前查询的状态流 ⇢ STARTED 收集 → View bind 或 Compose State 读取 → 布局或绘制
```

```mermaid
sequenceDiagram
    participant A as 页面
    participant B as 协调器
    participant C as 网络
    participant D as 数据库
    A->>B: 登记 A 版本 41
    A->>B: 登记 B 版本 42
    C->>D: 经仓库提交 B 版本 42
    D-->>A: 当前查询渲染 B
    C->>D: A 版本 41 迟到
    D->>D: 事务内拒绝过期结果
```

## 对着源码推演

### 1. 两套取消系统之间缺的那根线

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/CancellableContinuation.kt:423-435`

```kotlin
// 导读：kotlinx 先安装取消关系，再执行注册块。与第 05 课普通 suspendCoroutine 的保证不同。
public suspend inline fun <T> suspendCancellableCoroutine(
    crossinline block: (CancellableContinuation<T>) -> Unit
): T =
    suspendCoroutineUninterceptedOrReturn { uCont ->
        val cancellable = CancellableContinuationImpl(uCont.intercepted(), resumeMode = MODE_CANCELLABLE)
        /*
         * For non-atomic cancellation we setup parent-child relationship immediately
         * in case when `block` blocks the current thread (e.g. Rx2 with trampoline scheduler), but
         * properly supports cancellation.
         */
        cancellable.initCancellability()
        block(cancellable)
        cancellable.getResult()
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:135-143`

```kotlin
// 导读：OkHttp 标记取消并尝试中断当前交换或正在建立的连接，不会撤回已经提交的远端写入。
override fun cancel() {
  if (canceled) return // Already canceled.

  canceled = true
  exchange?.cancel()
  connectionToCancel?.cancel()

  eventListener.canceled(this)
}
```

教学桥接（一次性、小文本、每次创建新 Call；仅示范成功、I/O 失败和取消，不是完整网络层）：

```kotlin
suspend fun fetch(client: OkHttpClient, request: Request): String =
    suspendCancellableCoroutine { cont ->
        val call = client.newCall(request)
        cont.invokeOnCancellation { call.cancel() } // Job 的取消传给 OkHttp
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                cont.resumeWith(Result.failure(e))
            }
            override fun onResponse(call: Call, response: Response) {
                val result = try {
                    response.use { r ->             // 在 worker 消费，交出去的是值，不是流
                        if (!r.isSuccessful) throw IOException("HTTP ${r.code}")
                        Result.success(r.body!!.string())
                    }
                } catch (e: IOException) {
                    Result.failure<String>(e)      // 回调内的读异常也要自己交付
                }
                cont.resumeWith(result)
            }
        })
    }
```

这里依赖 OkHttp 单次终结回调契约。不要再写 `if (cont.isActive)` 当作原子锁；检查后仍可能取消。资源已在交付前关闭，所以即使取消赢了，主线程也没有一份待关的 Response。同步 Java 调用者同样需要保留 Call 做取消，并在 finally 或 try-with-resources 里释放响应。

### 2. 让旧结果无法污染新页面

| 时点 | 操作 | 当前意图 | 应保持的事实 |
|---|---|---|---|
| t0 | 查 A，登记版本 41 | A/41 | 接受 41 的条件已写入 |
| t1 | 改查 B，登记 42 | B/42 | 请求取消 41，但不假定它已停 |
| t2 | 旋转，换 View owner | B/42 | 同一 store 的 VM 可保留，旧 View 停止接收 |
| t3 | 42 返回并提交 | B/42 | UI 只订阅 B 对应数据 |
| t4 | 41 才提交 | B/42 | 事务内发现旧代，不得覆盖当前结果 |
| t5 | B 再刷新，登记 43 | B/43 | 仅按 query 比较也会失效，42 不得覆盖 43 |

教学伪代码：`active` 的登记与提交都要由同一个串行写入边界维护，且登记顺序遵循用户意图。若跨进程恢复，版本要来自可恢复且不冲突的来源，不能随意归零。

```kotlin
// 新意图先由单一协调者按输入顺序登记，再放行请求。
db.withTransaction {
    if (dao.active(screenId) != token) return@withTransaction // 过期，整次放弃
    dao.replacePartition(token.query, rows)                   // 校验与写入不能拆开
    dao.markLoaded(screenId, token.revision)
}
```

上例假定单一列表写入者；若多个页面或 WorkManager 同写某个分区，需要把冲突版本提升到共享分区，或用服务端版本做条件更新。仅在 VM 提交前检查一次、然后异步写库，会留下检查与执行之间的 race。错误、空态和 finally 中的 loading=false 也必须按 token 归属，不能只保护成功数据。

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/coroutines/FlowBuilder.kt:36-39`

```kotlin
// 导读：提交后 UI 看见的是重新查询的结果。观察链不会替你判断哪次响应更新。
): Flow<R> =
    db.invalidationTracker.createFlow(*tableNames, emitInitialState = true).conflate().map {
        performSuspending(db, true, inTransaction, block)
    }
```

### 3. 旋转究竟应该重启哪一层？

让 Activity 或导航 entry 决定 VM 身份；页面在 STARTED 收集，旋转只替换渲染订阅。不要同时在 VM.init、Fragment.onStart、LaunchedEffect(Unit) 都发首次请求。要离页停止网络就明确选更短的 owner；要求进程回收后补做的写操作再考虑 WorkManager。先说明产品语义，才谈正确生命周期。

### cancel 发生在两个 return 之间，谁还欠一次 close？

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:199-206`

```kotlin
// 导读：这是本课所用 OkHttp 4.10.0 的链返回检查。若此刻已经取消，库关掉刚取得的响应并改走异常出口。
var calledNoMoreExchanges = false
try {
  val response = chain.proceed(originalRequest)
  if (isCanceled()) {
    response.closeQuietly()
    throw IOException("Canceled")
  }
  return response
```

若把取消时刻向后挪到检查完成之后，就不能再依赖这几行替业务释放资源。顺着前面的 `fetch` 逐段推：

| 取消窗口 | 负责处理的边界 | 仍不能假定什么 |
|---|---|---|
| 下游还在等待 | 取消处理器通知 Call，传输尝试中断 | 远端可能已经受理 |
| 链刚返回，库已观察到取消 | 本段关响应再抛 IOException | 不代表所有取消都一定走到这几行 |
| 已进入回调读取 body | 回调里的 use 无论成功还是读失败都负责关闭 | 检查一次 isActive 无法替代 finally |
| 已读成字符串，调用者尚未恢复 | 交付的是值而不是资源；调用者可能因取消收不到 | 已经开始的数据库写入不会自动回滚 |

第 64 课继续把这条线延伸到外部写入。回调投递、资源所有权、提交授权分别有自己的最后一道检查，少一层就能构造不同的失败用例。

## 设计模式与取舍

Repository 统一数据入口，Adapter 桥接回调，Observer 传递快照，Token 是提交前置条件而非万能模式。单一数据源降低双写冲突，代价是必须设计数据库分区、失败状态和缓存时效。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | UI 发意图，VM 协调，网络读字节，DAO 决定能否提交。 |
| OCP | 新增离线源不改变 UI 观察协议。 |
| LSP | 任何网络替身都要尊重资源、完成和取消契约。 |
| ISP | 搜索页只要搜索与观察能力，不拿所有 DAO。 |
| DIP | 向 VM 注入可控制完成顺序的仓库。 |
| LoD | UI 不跨过仓库操纵 Dispatcher 或事务锁。 |

## 易混点与验证

- **不渲染与不写错**：丢弃旧 UI 回调挡不住旧 DAO 写；进程重建后错误仍会暴露。
- **重试与新意图**：区分同一业务操作重试的幂等 ID 与显示请求的新版本号，不要每次传输重试都生成新的订单身份。
- **验证矩阵**：[JVM 实验](../labs/README.md)用本地拦截器验证这段桥接的成功、HTTP 错误、I/O 失败和取消，并用串行模型核对乱序提交。实际应用还需分别测试旋转、停止后返回、离线重试、读取异常、进程恢复、同 query 连续刷新。记录 `screenId/revision`、线程、入库是否接受、活跃 owner 数，不记录原始搜索词或令牌。

[闭卷练习 32](../exercises/32-feed.md) · ← [63 Car App 与 TV：为什么触摸页面不能照搬](63-car-tv.md) · [内容目录](../CONTENTS.md) · [64 资深实战：为跨进程离线搜索做架构评审](64-senior.md) →
