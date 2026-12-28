# 49 · Okio、DNS 与 TLS：首字节花在哪

← [48 Retrofit suspend：返回值、线程与取消](48-retrofit-suspend.md) · [内容目录](../CONTENTS.md) · [50 OkHttp 5 Fast Fallback 与 HTTP/2 流控](50-okhttp5.md) →

> **本课目标**：串联分段缓冲、解析、建连与安全握手的观测点。在仓库根目录运行 `python3 tools/study.py show 49` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

一个请求到首字节用了 900 ms，body 读完又花两秒。DNS、建连、TLS、服务器处理、缓冲和业务解析，哪一步值得优化？不要从一个总时间猜瓶颈。

> **源码范围**：OkHttp 4.10.0、Okio 3.0.0。分开观察建连与正文读取，这不是两个连续的必经网络事件。

## 先走调用链

```text
需要新连接时：RouteSelector → Dns.lookup → 逐候选路由建连 → TLS 协商与身份验证 → 发送请求
响应侧：ResponseBody.source → RealBufferedSource.request → commonRequest → 底层 Source.read → Buffer
生命周期：读完或关闭 → 第 18 课的交换释放
```

```mermaid
sequenceDiagram
    participant A as 调用方
    participant B as 路由器
    participant C as DNS
    participant D as 连接
    participant E as TLS
    participant F as 响应流
    participant G as 解析器
    A->>B: 没有合适的复用连接
    B->>C: 查询候选地址
    B->>D: 尝试 TCP
    D->>E: 协商并校验身份
    D->>F: 收到 HTTP 数据
    G->>F: 按需求填充缓冲
```

## 对着源码推演

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RouteSelector.kt:161-169`

```kotlin
// 导读：有解析需求才调用地址所配置的 Dns，空列表也是失败。代理与数字地址路径需另看。
eventListener.dnsStart(call, socketHost)

// Try each address for best behavior in mixed IPv4/IPv6 environments.
val addresses = address.dns.lookup(socketHost)
if (addresses.isEmpty()) {
  throw UnknownHostException("${address.dns} returned no addresses for $socketHost")
}

eventListener.dnsEnd(call, socketHost, addresses)
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealConnection.kt:379-385`

```kotlin
// 导读：建立会话后还要检查目标主机名，拿到 session 并不表示业务身份校验全部结束。
sslSocket.startHandshake()
// block for session establishment
val sslSocketSession = sslSocket.session
val unverifiedHandshake = sslSocketSession.handshake()

// Verify that the socket's certificates are acceptable for the target host.
if (!address.hostnameVerifier!!.verify(address.url.host, sslSocketSession)) {
```

**源码 · okhttp:4.10.0**　`ok!okhttp3/internal/connection/RealConnection.kt:410-412`

```kotlin
// 导读：配置的证书固定策略还有独立检查入口；排障应保留平台信任校验并核对正确域名与证书部署。
certificatePinner.check(address.url.host) {
  handshake!!.peerCertificates.map { it as X509Certificate }
}
```

连接池复用可能省去本次新建连接及握手。若本次没有 dnsStart 事件，先看 cache、复用和代理，不可直接写“DNS=0 ms”。若有多条路由，多次连接尝试也不能简单算成服务器处理时间。

**源码 · okio-jvm:3.0.0**　`io!commonMain/okio/internal/-RealBufferedSource.kt:56-63`

```kotlin
// 导读：先看缓冲字节够不够，不足才循环填充。底层可给更多、给较少或报告 EOF。
internal inline fun RealBufferedSource.commonRequest(byteCount: Long): Boolean {
  require(byteCount >= 0L) { "byteCount < 0: $byteCount" }
  check(!closed) { "closed" }
  while (buffer.size < byteCount) {
    if (source.read(buffer, Segment.SIZE.toLong()) == -1L) return false
  }
  return true
}
```

例如缓冲已有 6 字节，解析一个 8 字节头，request(8) 可以从下游多读一段而不只是 2 字节。之后同一缓冲的读取未必需要另一轮 socket 调用。反过来，解析器无上限地要求整份正文仍可能占满内存。Java try-with-resources 与 Kotlin use 都应覆盖异常路径。分段传输降低频繁分配，却不能自动限制应用把所有段拼成一个大 String。

### 头部需要 8 字节，流在第 6 字节结束：失败时数据还在哪里？

**源码 · okio-jvm:3.0.0**　`io!commonMain/okio/internal/-RealBufferedSource.kt:47-54`

```kotlin
// 导读：exhausted 在内存空时可能继续向下读；require 则在 request 不足时主动抛出 EOFException。它们都不只是查看一个布尔字段。
internal inline fun RealBufferedSource.commonExhausted(): Boolean {
  check(!closed) { "closed" }
  return buffer.exhausted() && source.read(buffer, Segment.SIZE.toLong()) == -1L
}

internal inline fun RealBufferedSource.commonRequire(byteCount: Long) {
  if (!request(byteCount)) throw EOFException()
}
```

**源码 · okio-jvm:3.0.0**　`io!commonMain/okio/internal/-RealBufferedSource.kt:142-152`

```kotlin
// 导读：注意这里特指目标是 Buffer 的 readFully 重载。在 EOF 路径，会先把剩余缓冲全部移进目标，再把异常抛出去。
internal inline fun RealBufferedSource.commonReadFully(sink: Buffer, byteCount: Long) {
  try {
    require(byteCount)
  } catch (e: EOFException) {
    // The underlying source is exhausted. Copy the bytes we got before rethrowing.
    sink.writeAll(buffer)
    throw e
  }

  buffer.readFully(sink, byteCount)
}
```

用三份相同的独立输入，底层总共只有 6 字节：

| 调用 | 结果 | 失败后已读入的字节 |
|---|---|---|
| `request(8)` | false | 保留在源缓冲中 |
| `require(8)` | 抛 EOFException | 同样保留在源缓冲中 |
| `readFully(target,8)` | 抛 EOFException | 这个重载把 6 字节转到 target |

所以“调用失败”不等于“双方缓冲都未改变”。若协议不允许消费半个头，先确认长度再按字段读取；若是分块落盘，记录实际接受量与校验状态再决定是否续传。`exhausted()` 也可能在下游等待，不能把它放在主线程当无阻塞轮询。用 [Okio 实验](../labs/KotlinLab.kt) 对照三个调用，不经过 socket。

## 设计模式与取舍

Okio 的 Source 与 Buffer 是分层包装，DNS 是可替换策略。复用和预读减少往返，代价是更难用一条时间戳判断成本归属。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 地址解析与内容解析分开。 |
| OCP | 用 EventListener 扩展观测。 |
| LSP | 替换解析器也要遵守取消与超时约定。 |
| ISP | 流式导入只要求顺序读取接口。 |
| DIP | 仓库依赖内容流，不依赖 socket 实现。 |
| LoD | 不要在页面层管理证书或缓存内部对象。 |

## 易混点与验证

- **首字节与完整内容**：responseHeadersEnd 不是业务消费结束；读 body 与解析往往交织。
- **EOF 与暂时没有数据**：阻塞 Source 的 -1 表示结束，不是叫你无限重试。
- **验证**：分别做冷连接、复用连接、受控慢响应和慢解析四组实验；同一时钟记录 DNS、连接、头、body 与最终提交，重叠阶段不做机械加法。

[闭卷练习 49](../exercises/49-okio.md) · ← [48 Retrofit suspend：返回值、线程与取消](48-retrofit-suspend.md) · [内容目录](../CONTENTS.md) · [50 OkHttp 5 Fast Fallback 与 HTTP/2 流控](50-okhttp5.md) →
