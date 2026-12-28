# 17 · Retry、重定向与 HTTP 缓存：一次调用的多条路

← [16 Interceptor：为什么请求与响应的日志是反序](16-interceptors.md) · [内容目录](../CONTENTS.md) · [18 连接池与 ResponseBody：谁让连接回到可用状态](18-connection.md) →

> **本课目标**：手推 302、缓存直返、条件请求 304 和重放限制。在仓库根目录运行 `python3 tools/study.py show 17` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

服务端日志明明写 304，业务拿到的却是 200 和完整内容。读这段要分两层：外层决定要不要再走一轮，缓存层决定这一轮需不需要网络、最后交出哪份 body。

> **源码范围**：OkHttp 4.10.0。

## 先走调用链

```text
RetryAndFollowUp.intercept → 下游 proceed → IOException 时判断 recover，正常响应时判断 followUpRequest
CacheInterceptor.intercept → CacheStrategy.Factory.compute → 直接用缓存、发请求或无法满足
条件请求 → 网络 304 → 合并元数据并保留缓存实体 → 返回上层；重定向则外层可能再次入链
```

```mermaid
sequenceDiagram
    participant A as 重试层
    participant B as 缓存层
    participant C as 本地缓存
    participant D as 服务器
    A->>B: 发起本轮
    B->>C: 查找可用表示
    B->>D: 过期时带 ETag 验证
    D-->>B: 304 无新实体
    B-->>A: 旧正文与合并后的元数据
```

## 对着源码推演

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RetryAndFollowUpInterceptor.kt:151-160`

```kotlin
// 导读：这是传输异常的恢复门槛，不是“所有失败重试固定次数”。
if (!client.retryOnConnectionFailure) return false

// We can't send the request body again.
if (requestSendStarted && requestIsOneShot(e, userRequest)) return false

// This exception is fatal.
if (!isRecoverable(e, requestSendStarted)) return false

// No more routes to attempt.
if (!call.retryAfterFailure()) return false
```

请求已经发出且 body 只能读一次时不能盲目重放。即使字节可重放，也不能证明服务端没有执行上一笔提交。302 等 HTTP 响应走 `followUpRequest`，不是 catch 分支；新目标、方法、配置、body 可重放性都会影响决定。`RetryAndFollowUpInterceptor.kt:119–127` 会检查后续请求体、关闭旧 body 并限制 follow-up，别把它当所有 I/O 恢复的计数器。

| networkRequest | cacheResponse | 本轮动作 |
|---|---|---|
| 无 | 无 | 不能上网也无可用表示时，合成 504 |
| 无 | 有 | 直接取缓存 |
| 有 | 无 | 正常网络请求 |
| 有 | 有 | 带验证条件访问网络，保留旧表示待判定 |

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/cache/CacheInterceptor.kt:79-85`

```kotlin
// 导读：两者都为空的情况已在前面返回，所以这里才可以使用非空断言。
if (networkRequest == null) {
  return cacheResponse!!.newBuilder()
      .cacheResponse(stripBody(cacheResponse))
      .build().also {
        listener.cacheHit(call, it)
      }
}
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/cache/CacheInterceptor.kt:105-114`

```kotlin
// 导读：从旧 Response 构建，合并头并记录网络与缓存来源；关闭的是这次网络响应体。
if (networkResponse?.code == HTTP_NOT_MODIFIED) {
  val response = cacheResponse.newBuilder()
      .headers(combine(cacheResponse.headers, networkResponse.headers))
      .sentRequestAtMillis(networkResponse.sentRequestAtMillis)
      .receivedResponseAtMillis(networkResponse.receivedResponseAtMillis)
      .cacheResponse(stripBody(cacheResponse))
      .networkResponse(stripBody(networkResponse))
      .build()

  networkResponse.body!!.close()
```

例：本地 200 保存了 ETag，已过期且策略允许验证。`CacheStrategy.kt:200–201` 选择 `If-None-Match`。若网络回 304，最终仍可用原 200 的实体，`response.networkResponse?.code` 显示 304；若回带新内容的 200，则走替换路径。需要实际配置 Cache、响应可存储且条目可用，不能只因 URL 相同就推断命中。Java 看 `networkResponse()` 时也要判 null。

### 给定 POST 和重定向，下一次请求真的还带正文吗？

固定在 OkHttp 4.10.0，允许跟随、有合法 Location、同 scheme、无额外认证分支。先构造后续请求，再判断**那份后续请求**的 body 能不能重发；这不是 `retryOnConnectionFailure` 的异常路径。

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RetryAndFollowUpInterceptor.kt:305-315`

```kotlin
// 导读：对允许请求体的方法，307 和 308 有专门的保留规则。对普通 POST 而言，302 走另一条分支。
if (HttpMethod.permitsRequestBody(method)) {
  val responseCode = userResponse.code
  val maintainBody = HttpMethod.redirectsWithBody(method) ||
      responseCode == HTTP_PERM_REDIRECT ||
      responseCode == HTTP_TEMP_REDIRECT
  if (HttpMethod.redirectsToGet(method) && responseCode != HTTP_PERM_REDIRECT && responseCode != HTTP_TEMP_REDIRECT) {
    requestBuilder.method("GET", null)
  } else {
    val requestBody = if (maintainBody) userResponse.request.body else null
    requestBuilder.method(method, requestBody)
  }
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/http/RetryAndFollowUpInterceptor.kt:118-128`

```kotlin
// 导读：若候选请求仍携带 one-shot 正文，直接把本轮响应交回上层；真的要继续才关中间体并推进 follow-up 计数。
val followUpBody = followUp.body
if (followUpBody != null && followUpBody.isOneShot()) {
  closeActiveExchange = false
  return response
}

response.body?.closeQuietly()

if (++followUpCount > MAX_FOLLOW_UPS) {
  throw ProtocolException("Too many follow-up requests: $followUpCount")
}
```

| 输入 | 下一步 | 容易错在哪 |
|---|---|---|
| POST → 302 | 普通 POST 转为 GET，舍弃旧正文 | 不能用第一次的 body 断言下一跳必然无法发送 |
| POST → 307，可重复读取 | 保留方法与请求体，可跟随 | 路由改变不等于业务操作天然幂等 |
| POST → 307，one-shot | 该分支返回原响应，不盲重放 | 不一定转为 onFailure，调用方仍要处理响应 |

再对照缓存：过期且具备 ETag 时用验证请求；如果 `only-if-cached` 又没有可用表示，本地就能产生 504。这可以在 [本地实验](../labs/KotlinLab.kt) 中验证：空缓存、禁止访问网络，检查最终 code、networkResponse 和实际连接尝试，不需要真的等服务器超时。

## 设计模式与取舍

CacheStrategy 将决策结果交给执行者，Retry 层像控制循环。分层允许缓存和重定向配合，代价是顶层状态码不等于全部线上事实。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分离新鲜度计算、网络动作和业务补偿。 |
| OCP | 在业务层扩展幂等策略，不修改连接恢复逻辑。 |
| LSP | 缓存表示需要匹配请求条件，不能用另一用户的数据替代。 |
| ISP | 调用方只需最终实体与必要的来源信息。 |
| DIP | 仓库面向请求接口，缓存策略由客户端装配。 |
| LoD | 不要让页面依赖磁盘缓存的内部 key 布局。 |

## 易混点与验证

- **no-cache 与 no-store**：前者强调复用前验证，后者限制存储；具体还要看客户端策略和已有条目。
- **重定向与异常恢复**：关闭 retryOnConnectionFailure 不等于同时禁用所有重定向。
- **验证（需受控 HTTP 服务）**：先完整读取并关闭可缓存的 200，再让同 URL 过期，服务端按 ETag 回 304。对比最终 code、两份来源 code 和服务端计数，不对来源对象二次读 body。

[闭卷练习 17](../exercises/17-retry-cache.md) · ← [16 Interceptor：为什么请求与响应的日志是反序](16-interceptors.md) · [内容目录](../CONTENTS.md) · [18 连接池与 ResponseBody：谁让连接回到可用状态](18-connection.md) →
