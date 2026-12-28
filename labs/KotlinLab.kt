import java.io.IOException
import java.io.EOFException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.coroutines.Continuation
import kotlin.coroutines.resume
import kotlin.coroutines.suspendCoroutine
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.*
import okhttp3.*
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import okio.ForwardingSource
import okio.buffer

private fun deferredValue() {
    var attempts = 0
    val label by lazy {
        if (++attempts == 1) error("first attempt")
        StringBuilder().apply { append("ab") }.let { it.length }
    }
    check(runCatching { label }.isFailure)
    check(label == 2 && label == 2 && attempts == 2)
    println("04 OK  三次读取，初始化 $attempts 次，结果 $label")
}

private suspend fun twoTimings() = coroutineScope {
    val events = mutableListOf<String>()
    lateinit var later: Continuation<Int>
    val job = launch(start = CoroutineStart.UNDISPATCHED) {
        val first = suspendCoroutine<Int> { it.resume(1); events += "register1" }
        events += "result$first"
        val second = suspendCoroutine<Int> { later = it; events += "register2" }
        events += "result$second"
    }
    events += "outside"
    later.resume(2)
    job.join()
    check(events == listOf("register1", "result1", "register2", "outside", "result2"))
    println("05 OK  $events")
}

private suspend fun failureBoundary() {
    var cleaned = false
    try {
        coroutineScope {
            launch(start = CoroutineStart.UNDISPATCHED) {
                try { awaitCancellation() } finally { cleaned = true }
            }
            launch { throw IOException("avatar") }
        }
        error("scope must fail")
    } catch (_: IOException) {
        check(cleaned)
    }
    supervisorScope {
        val avatar = async { throw IOException("avatar") }
        val rows = async { listOf(1, 2) }
        try { avatar.await() } catch (_: IOException) { /* 允许头像为空 */ }
        check(rows.await().size == 2 && isActive)
    }
    println("06 OK  普通父等待清理；监督父保留列表")
}

private suspend fun latestState() = coroutineScope {
    val state = MutableStateFlow("A")
    val release = CompletableDeferred<Unit>()
    val seen = mutableListOf<String>()
    val job = launch(start = CoroutineStart.UNDISPATCHED) {
        state.take(2).collect {
            seen += it
            if (it == "A") release.await()
        }
    }
    for (value in listOf("B", "A", "C")) state.value = value
    release.complete(Unit)
    job.join()
    check(seen == listOf("A", "C"))
    println("07 OK  写 A → B → A → C，慢订阅者看到 $seen")
}

private suspend fun deliveryContracts() {
    val channel = Channel<Int>(capacity = 1)
    check(channel.trySend(7).isSuccess)
    val full = channel.trySend(8)
    check(full.isFailure && !full.isClosed)
    channel.close()
    check(channel.trySend(9).isClosed)
    check(channel.receiveCatching().getOrThrow() == 7 && channel.receiveCatching().isClosed)
    val events = MutableSharedFlow<Int>(replay = 0, extraBufferCapacity = 1)
    check(events.tryEmit(7) && events.tryEmit(8) && events.replayCache.isEmpty())
    val seen = events.onSubscription { events.emit(9) }.first()
    check(seen == 9)
    println("37 OK  通道满与关闭不同；无订阅者的 SharedFlow 不保留额外缓冲")
}

private fun rejectionAndCache() {
    val executor = Executors.newSingleThreadExecutor().apply { shutdown() }
    val dispatcher = Dispatcher(executor)
    val client = OkHttpClient.Builder().dispatcher(dispatcher)
        .dns(object : Dns {
            override fun lookup(hostname: String): List<java.net.InetAddress> = error("unexpected DNS")
        }).build()
    val request = Request.Builder().url("https://example.invalid/feed").build()
    var failedOn: Thread? = null
    client.newCall(request).enqueue(object : Callback {
        override fun onFailure(call: Call, e: IOException) {
            check(e.cause is java.util.concurrent.RejectedExecutionException)
            failedOn = Thread.currentThread()
        }
        override fun onResponse(call: Call, response: Response) {
            response.close()
            error("unexpected response")
        }
    })
    check(failedOn === Thread.currentThread() && dispatcher.runningCallsCount() == 0)
    println("15 OK  被拒绝的异步请求在提交线程通知失败，running 已归零")
    val offline = request.newBuilder().cacheControl(CacheControl.FORCE_CACHE).build()
    client.newCall(offline).execute().use {
        check(it.code == 504 && it.networkResponse == null && it.cacheResponse == null)
    }
    println("17 OK  only-if-cached 没有缓存，未发网络也能返回 504")
}

private fun partialRead() {
    // Do not use Buffer directly as the source: force the RealBufferedSource path.
    fun sixBytes() = object : ForwardingSource(Buffer().writeUtf8("123456")) {}.buffer()
    sixBytes().use { check(!it.request(8) && it.readUtf8() == "123456") }
    sixBytes().use { source ->
        check(runCatching { source.require(8) }.exceptionOrNull() is EOFException)
        check(source.readUtf8() == "123456")
    }
    sixBytes().use { source ->
        val sink = Buffer()
        check(runCatching { source.readFully(sink, 8) }.exceptionOrNull() is EOFException)
        check(source.exhausted() && sink.readUtf8() == "123456")
    }
    println("49 OK  同为 EOF，require 与 readFully(Buffer, n) 保留字节的位置不同")
}

private fun wrap(name: String, log: MutableList<String>) = Interceptor { chain ->
    log += "$name+"
    try { chain.proceed(chain.request()) } finally { log += "$name-" }
}

private fun localHttp() {
    val entered = CountDownLatch(1)
    val release = CountDownLatch(1)
    val complete = CountDownLatch(2)
    val count = AtomicInteger()
    val dispatcher = Dispatcher().apply { maxRequestsPerHost = 1 }
    val log = mutableListOf<String>()
    val client = OkHttpClient.Builder().dispatcher(dispatcher)
        .addInterceptor(wrap("A", log)).addInterceptor(wrap("B", log))
        .addInterceptor { chain ->
            // 末端不调用 proceed；不会进入 DNS、连接或网络拦截器。
            entered.countDown()
            check(release.await(5, TimeUnit.SECONDS))
            log += "local"
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(200).message("OK").body("sample".toResponseBody()).build()
        }.build()
    val request = Request.Builder().url("https://example.invalid/feed").build()
    val listener = object : Callback {
        override fun onFailure(call: Call, e: IOException) { complete.countDown() }
        override fun onResponse(call: Call, response: Response) {
            response.use { if (it.body!!.string() == "sample") count.incrementAndGet() }
            complete.countDown()
        }
    }
    try {
        val first = client.newCall(request)
        first.enqueue(listener)
        check(entered.await(5, TimeUnit.SECONDS))
        client.newCall(request).enqueue(listener)
        check(dispatcher.queuedCallsCount() == 1 && dispatcher.runningCallsCount() == 1)
        check(runCatching { first.execute().close() }.exceptionOrNull() is IllegalStateException)
        println("15 OK  running=1，queued=1；同一 Call 不可二次执行")
        release.countDown()
        check(complete.await(5, TimeUnit.SECONDS) && count.get() == 2)
        val one = listOf("A+", "B+", "local", "B-", "A-")
        check(log == one + one)
        println("16 OK  真实应用拦截器顺序：$one × 2")
    } finally {
        release.countDown()
        dispatcher.executorService.shutdownNow()
    }
}

private suspend fun callbackBridge() = coroutineScope {
    val entered = CompletableDeferred<Call>()
    val release = CountDownLatch(1)
    val dispatcher = Dispatcher()
    val client = OkHttpClient.Builder().dispatcher(dispatcher).addInterceptor { chain ->
        val path = chain.request().url.encodedPath
        if (path == "/slow") {
            entered.complete(chain.call())
            check(release.await(5, TimeUnit.SECONDS))
        }
        if (path == "/broken") throw IOException("offline")
        Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
            .code(if (path == "/busy") 503 else 200)
            .message("local").body("result".toResponseBody()).build()
    }.build()
    fun request(path: String) = Request.Builder().url("https://example.invalid/$path").build()
    try {
        check(fetch(client, request("ok")) == "result")
        for ((path, reason) in mapOf("busy" to "HTTP 503", "broken" to "offline")) {
            val error = runCatching { fetch(client, request(path)) }.exceptionOrNull()
            check(error is IOException && error.message == reason)
        }
        val job = launch { fetch(client, request("slow")); error("late delivery") }
        val call = entered.await()
        check(!call.isCanceled())
        job.cancelAndJoin()
        check(call.isCanceled())
        val idle = CompletableDeferred<Unit>()
        dispatcher.idleCallback = Runnable { idle.complete(Unit) }
        release.countDown()
        idle.await()
        println("32 OK  实际桥接：200、503、IOException、Job.cancel → Call.cancel")
    } finally {
        release.countDown()
        dispatcher.executorService.shutdownNow()
    }
}

private fun lateResults() {
    // 仅模拟串行的提交边界；这里没有 Android 或 SQLite。
    data class Token(val query: String, val revision: Int)
    val intents = listOf(Token("A", 41), Token("B", 42), Token("A", 43))
    val active = intents.last()
    val results = intents.reversed()
    val wrong = results.last { it.query == active.query }
    val accepted = results.filter { it == active }
    check(wrong.revision == 41 && accepted == listOf(active))
    println("32 OK  只看 query 会落到 41；同时核对 revision 仅接受 43")
}

fun main() = runBlocking {
    withTimeout(15_000) {
        deferredValue()
        twoTimings()
        failureBoundary()
        latestState()
        deliveryContracts()
        localHttp()
        rejectionAndCache()
        partialRead()
        callbackBridge()
        lateResults()
    }
}
