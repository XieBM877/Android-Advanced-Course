# 18 · 连接池与 ResponseBody：谁让连接回到可用状态

← [17 Retry、重定向与 HTTP 缓存：一次调用的多条路](17-retry-cache.md) · [内容目录](../CONTENTS.md) · [46 Retrofit 动态代理：接口如何变成可执行方法](46-retrofit.md) →

> **本课目标**：区分 Call、Exchange、Connection、流与关闭责任。在仓库根目录运行 `python3 tools/study.py show 18` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

回调已经结束，为什么连接还不能复用？调度器记的是执行单元，连接层记的是交换和流。一个 Call 可经历多个 Exchange；一条 HTTP/2 连接也可同时服务多个流。

> **源码范围**：OkHttp 4.10.0。

## 先走调用链

```text
查找：ExchangeFinder → RealConnectionPool.callAcquirePooledConnection → isEligible → 绑定到 Call
使用：CallServerInterceptor → ResponseBody → 读取 EOF 或关闭 → Exchange 通知 messageDone
收尾：messageDone 与 noMoreExchanges 汇合 → callDone → 释放 Call 持有关系 → 空闲策略选择保留或关闭
```

```mermaid
sequenceDiagram
    participant A as 调用
    participant B as 连接池
    participant C as 响应体
    participant D as 业务方
    A->>B: 找合适连接
    B-->>A: 绑定可用连接
    A->>C: 交付可读取流
    D->>C: 读取并关闭
    C-->>A: 通知流结束
    A->>B: 不再交换时解除占用
```

## 对着源码推演

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealConnectionPool.kt:83-90`

```kotlin
// 导读：在候选连接自己的锁里同时检查和获取，避免刚判断有名额就被别人占走。
for (connection in connections) {
  synchronized(connection) {
    if (requireMultiplexed && !connection.isMultiplexed) return@synchronized
    if (!connection.isEligible(address, routes)) return@synchronized
    call.acquireConnectionNoEvents(connection)
    return true
  }
}
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealConnection.kt:532-538`

```kotlin
// 导读：先看分配上限、是否禁止新交换和非 host 条件，再判断同 host。跨 host 的后续限制更严格。
if (calls.size >= allocationLimit || noNewExchanges) return false

// If the non-host fields of the address don't overlap, we're done.
if (!this.route.address.equalsNonHost(address)) return false

// If the host exactly matches, we're done: this connection can carry the address.
if (address.url.host == this.route().address.url.host) {
```

普通 HTTP/1.x 连接大多一次服务一个交换；HTTP/2 可多路复用但仍有流上限。池中有对象不代表可用，也不意味着同域一定复用。`maxIdleConnections` 管空闲保留，不是第 15 课的并发请求数。还要考虑路由、健康检查与协议等。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:295-300`

```kotlin
// 导读：两个方向都结束只表示本次交换结束，还得确认后面不会有新的 Exchange。
if (requestDone && requestBodyOpen || responseDone && responseBodyOpen) {
  if (requestDone) requestBodyOpen = false
  if (responseDone) responseBodyOpen = false
  bothStreamsDone = !requestBodyOpen && !responseBodyOpen
  callDone = !requestBodyOpen && !responseBodyOpen && !expectMoreExchanges
}
```

假设已发完请求，响应刚交还用户：`requestBodyOpen=false`，`responseBodyOpen=true`。即使 `expectMoreExchanges=false`，仍不能完成 Call。反过来重定向关闭旧响应后还准备下一跳，也不能过早释放整个调用。两种结束信号谁先到都有可能，所以 `noMoreExchanges` 也会检查流状态。

**源码 · okhttp:4.10.0**　`ok!okhttp3/ResponseBody.kt:186-192`

```kotlin
// 导读：string 用 use 消费并关闭 source。不是缓存字符串，读过后不能依赖再读一次。
fun string(): String = source().use { source ->
  source.readString(charset = source.readBomAsCharset(charset()))
}

private fun charset() = contentType()?.charset(UTF_8) ?: UTF_8

override fun close() = source().closeQuietly()
```

教学示例（小响应；大文件应分块读取并限制内存）：

```kotlin
client.newCall(request).execute().use { response ->
    check(response.isSuccessful) // 失败路径也退出 use，关闭响应
    val text = response.body!!.string()
    consume(text)                // 若要多次用，传解析后的值，不要传已关闭的流
}
```

Java 用 `try (Response r = call.execute()) { ... }`。提前关闭不一定能保住底层 socket，协议是否可继续使用需要另判；**关闭责任**与**保证复用**是两个问题。

### 关闭一个响应后，池里到底发生了哪三种事？

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:377-391`

```kotlin
// 导读：先解除这个 Call 与连接的关联。只有最后一个占用者离开，才记录空闲时刻并询问池是否应交出 socket 关闭。
val calls = connection.calls
val index = calls.indexOfFirst { it.get() == this@RealCall }
check(index != -1)

calls.removeAt(index)
this.connection = null

if (calls.isEmpty()) {
  connection.idleAtNs = System.nanoTime()
  if (connectionPool.connectionBecameIdle(connection)) {
    return connection.socket()
  }
}

return null
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealConnectionPool.kt:105-116`

```kotlin
// 导读：已不接受新交换或不保留空闲连接时移出池；其他情况安排清理，返回 false 不是释放失败。
fun connectionBecameIdle(connection: RealConnection): Boolean {
  connection.assertThreadHoldsLock()

  return if (connection.noNewExchanges || maxIdleConnections == 0) {
    connection.noNewExchanges = true
    connections.remove(connection)
    if (connections.isEmpty()) cleanupQueue.cancelAll()
    true
  } else {
    cleanupQueue.schedule(cleanupTask)
    false
  }
```

对同一条 HTTP/2 连接 C，A、B 各有一条流。两者都不再发起后续交换，且各自关闭时该 Call 其他方向也已经完成：

1. A 先结束。`calls` 从两项变成一项，A 已释放，但 C 仍忙，不能因此关掉 B 的底层通道。
2. B 再结束。若 C 允许复用且池允许空闲，`calls` 变空，记录 `idleAtNs`，等后续复用或清理。
3. 若在第二步前连接被标为 `noNewExchanges`，最后一个占用者离开时池会移除它。`callDone` 在连接锁外执行实际 socket 关闭，避免将慢操作扩大成共享锁等待。

因此一条 `connectionReleased` 事件只说明该调用不再占有它。想证明复用，要在下一次 `connectionAcquired` 对照同一连接身份；想证明泄漏，先核实有哪些调用或响应体一直没有结束。

## 设计模式与取舍

连接池是 Resource Pool；ResponseBody 用流式、一次性接口避免强制完整缓冲。池化节约建连成本，但要求每个借用者把释放责任写清楚。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 连接选择、流消费、调度记账各自独立。 |
| OCP | 可通过 EventListener 增加观测而不改池。 |
| LSP | 流式 body 不能当可反复读取的 ByteArray。 |
| ISP | 解析器只拿必要输入，接口声明谁负责 close。 |
| DIP | 上层依赖已解析的仓库结果而非具体 socket。 |
| LoD | 不要把连接池内部对象交给页面缓存。 |

## 易混点与验证

- **Dispatcher 空闲与资源释放**：onResponse 返回不等于转交出去的 body 已关。
- **断开与归还**：关闭 response 可能让连接继续复用，也可能促使其淘汰，不是必发 TCP 断开。
- **验证（需网络测试环境）**：固定协议和主机，监听 connectionAcquired、responseBodyEnd、connectionReleased、callEnd。比较完整读取和提前关闭，记录连接身份，不能仅凭耗时猜复用。

[闭卷练习 18](../exercises/18-connection.md) · ← [17 Retry、重定向与 HTTP 缓存：一次调用的多条路](17-retry-cache.md) · [内容目录](../CONTENTS.md) · [46 Retrofit 动态代理：接口如何变成可执行方法](46-retrofit.md) →
