# 16 · Interceptor：为什么请求与响应的日志是反序

← [15 RealCall 与 Dispatcher：第六个请求去哪了](15-real-call.md) · [内容目录](../CONTENTS.md) · [17 Retry、重定向与 HTTP 缓存：一次调用的多条路](17-retry-cache.md) →

> **本课目标**：画出嵌套栈，推导短路、重复 proceed 和边界。在仓库根目录运行 `python3 tools/study.py show 16` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

两个拦截器 A、B 依次注册，日志是 A 入、B 入、B 出、A 出。这不是两条反向链，而是一条同步调用栈，`proceed` 后面的代码要等下游返回。

> **源码范围**：OkHttp 4.10.0。

## 先走调用链

```text
普通 HTTP：RealCall.getResponseWithInterceptorChain → 应用拦截器 → RetryAndFollowUp → Bridge
→ Cache → Connect → 网络拦截器 → CallServer；Response 按调用栈反向返回
每一层：当前 chain.proceed(request) → copy(index+1) → interceptors[index].intercept(next)
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as 拦截器甲
    participant C as 拦截器乙
    participant D as 终点
    A->>B: 进入甲
    B->>C: proceed 进入乙
    C->>D: proceed 或短路
    D-->>C: 响应
    C-->>B: 先退出乙
    B-->>A: 再退出甲
```

## 对着源码推演

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealCall.kt:178-186`

```kotlin
// 导读：应用拦截器在重试与缓存外面。网络拦截器在 Connect 后，WebSocket 还有专门分支。
interceptors += client.interceptors
interceptors += RetryAndFollowUpInterceptor(client)
interceptors += BridgeInterceptor(client.cookieJar)
interceptors += CacheInterceptor(client.cache)
interceptors += ConnectInterceptor
if (!forWebSocket) {
  interceptors += client.networkInterceptors
}
interceptors += CallServerInterceptor(forWebSocket)
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RealInterceptorChain.kt:104-110`

```kotlin
// 导读：当前 index 选人，传给那个人的却是 index+1 的副本。如果交还自己就会原地递归。
// Call the next interceptor in the chain.
val next = copy(index = index + 1, request = request)
val interceptor = interceptors[index]

@Suppress("USELESS_ELVIS")
val response = interceptor.intercept(next) ?: throw NullPointerException(
    "interceptor $interceptor returned null")
```

用 `[A,B,Terminal]` 手推。入口 index=0 调 A，A 拿到的 chain 已是 1；A.proceed 进入 B，B 拿到 2；Terminal 直接构造 Response。若 B 短路，A 仍能执行返回后的代码，Terminal 不会调用。若下游抛出，普通的“出”日志会消失，耗时统计应放在 finally。

教学示例（Kotlin，记录时间而不消费响应体）：

```kotlin
val timing = Interceptor { chain ->
    val start = System.nanoTime()
    try {
        chain.proceed(chain.request()) // 返回的是仍需下游使用的 Response
    } finally {
        recordNanos(System.nanoTime() - start) // 此处不应再抛异常
    }
}
```

这个时间通常还不含返回后调用者读完整个 body 的耗时。Java 自定义实现由 `intercept(Chain)` 返回 Response，IOException 沿栈传播。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RealInterceptorChain.kt:95-101`

```kotlin
// 导读：已有关联 Exchange 时，本次 proceed 检查目的地与调用次数。
if (exchange != null) {
  check(exchange.finder.sameHostAndPort(request.url)) {
    "network interceptor ${interceptors[index - 1]} must retain the same host and port"
  }
  check(calls == 1) {
    "network interceptor ${interceptors[index - 1]} must call proceed() exactly once"
  }
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RealInterceptorChain.kt:112-116`

```kotlin
// 导读：回到上一层还检查 next.calls，堵住一次都没调的网络拦截器；尾端是例外。
if (exchange != null) {
  check(index + 1 >= interceptors.size || next.calls == 1) {
    "network interceptor $interceptor must call proceed() exactly once"
  }
}
```

普通应用拦截器可以短路，也可能多次调用 proceed，但再次尝试前要关闭上一份 body，并评估操作是否允许重放。网络拦截器身处一次已建立的交换中，不能拿应用层规则来改目的地或跳过交换。

### 一个调用内为什么外层只包一次，里层却能走两轮？

设 A 为应用拦截器，N 为网络拦截器。第一次网络响应是可跟随的 302，第二次返回 200，两跳都需要网络且无其他重试。重试与重定向控制器在 A 的下游、N 的上游，因此重复的是下游那段，不是从第 0 层重新开始。

```text
A 入
  N 入 /old  → N 出 302 → 关闭中间响应体
  N 入 /new  → N 出 200
A 出 200
```

`next.calls == 1` 限的是**一次已建立交换中的链实例**，不是一个 Call 生命周期只允许一次网络访问。每一跳 N 仍只对它拿到的那份 chain 调一次 proceed。若第二跳由可用缓存返回，第二对 N 日志也会消失。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RealInterceptorChain.kt:63-67`

```kotlin
// 导读：withConnectTimeout 返回新 chain，不会就地修改原对象；已有 Exchange 时更不允许在这个扩展点重新定义超时。
override fun withConnectTimeout(timeout: Int, unit: TimeUnit): Interceptor.Chain {
  check(exchange == null) { "Timeouts can't be adjusted in a network interceptor" }

  return copy(connectTimeoutMillis = checkDuration("connectTimeout", timeout.toLong(), unit))
}
```

例如应用拦截器执行 `chain.withConnectTimeout(2, SECONDS)` 后仍调用原 `chain.proceed(request)`，并没有把修改传下去。要在返回的那份链上继续。把这段拖到 network interceptor 又会撞上非空 exchange 的检查。定位时同时看“注册在哪一层”和“调用的是哪一个对象”。

## 设计模式与取舍

这是 Chain of Responsibility 与嵌套包装的结合。链决定下一站，拦截器可以包裹前后行为。顺序会影响可见内容：外层看到最终结果，内层可能观察多次中间响应。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 鉴权、计时、缓存各管一件事。 |
| OCP | 通过注册扩展链，先声明注册位置。 |
| LSP | 网络拦截器要保留目标并遵循一次 proceed。 |
| ISP | 扩展点只需 Interceptor 与它的 Chain。 |
| DIP | 测试用假终点而非真实网络服务器。 |
| LoD | 不要从拦截器跨层操作 RealConnection 私有状态。 |

## 易混点与验证

- **应用与网络层**：完整缓存命中不会进入网络拦截器；重定向可让一次逻辑调用发生多次交换。
- **读取与观察**：`body.string()` 会消费流，不是无害的日志操作。诊断避免输出敏感 header 与正文。
- **验证**：JVM 实验用三个真实 application interceptor 在末端生成本地响应，断言进入与返回顺序；不声称验证了真实网络层检查。

[闭卷练习 16](../exercises/16-interceptors.md) · ← [15 RealCall 与 Dispatcher：第六个请求去哪了](15-real-call.md) · [内容目录](../CONTENTS.md) · [17 Retry、重定向与 HTTP 缓存：一次调用的多条路](17-retry-cache.md) →
