import java.lang.reflect.Type
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.*
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import retrofit2.*
import retrofit2.http.*

interface FeedApi {
    @GET("items/{id}") fun item(@Path("id") id: Int, @Query("q") q: String?): Call<String>
    @GET("missing") suspend fun missing(): String
    @GET("missing") suspend fun status(): Response<String>
    @GET("empty") suspend fun empty(): String
    @GET("empty") suspend fun noContent(): Unit
    @GET("empty") suspend fun emptyResponse(): Response<String>
    @GET("slow") suspend fun slow(): String
}

interface BadApi {
    fun missingAnnotation(): Call<String>
}

interface InheritedBadApi : BadApi

private class TextFactory : Converter.Factory() {
    val resolutions = AtomicInteger()
    val conversions = AtomicInteger()
    override fun responseBodyConverter(type: Type, annotations: Array<Annotation>, retrofit: Retrofit): Converter<ResponseBody, *>? {
        if (type != String::class.java) return null
        resolutions.incrementAndGet()
        return Converter<ResponseBody, String> { conversions.incrementAndGet(); it.string() }
    }
}

private fun cancelBeforeCallback(client: OkHttpClient) {
    val callbacks = LinkedBlockingQueue<Runnable>()
    val converter = TextFactory()
    val api = Retrofit.Builder().baseUrl("https://example.invalid/api/").client(client)
        .callbackExecutor { callbacks.add(it) }.addConverterFactory(converter)
        .build().create(FeedApi::class.java)
    val call = api.item(42, null)
    var failure: Throwable? = null
    call.enqueue(object : Callback<String> {
        override fun onResponse(call: Call<String>, response: Response<String>) = error("unexpected delivery")
        override fun onFailure(call: Call<String>, t: Throwable) { failure = t }
    })
    val notify = checkNotNull(callbacks.poll(5, TimeUnit.SECONDS))
    check(converter.conversions.get() == 1 && failure == null)
    call.cancel()
    notify.run()
    check(failure is java.io.IOException && failure?.message == "Canceled")
    println("48 OK  普通 Call 的成功转换已完成，交付前取消仍走失败回调")
}

fun main() = runBlocking {
    val converter = TextFactory()
    val slowCall = CompletableDeferred<okhttp3.Call>()
    val go = java.util.concurrent.CountDownLatch(1)
    val client = OkHttpClient.Builder().addInterceptor { chain ->
        val path = chain.request().url.encodedPath
        if (path.endsWith("/slow")) {
            slowCall.complete(chain.call())
            check(go.await(5, java.util.concurrent.TimeUnit.SECONDS))
        }
        val status = when (path) {
            "/api/empty" -> 204
            "/api/missing" -> 404
            else -> 200
        }
        // No proceed: not even DNS is used by the test.
        okhttp3.Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
            .code(status).message("local").body((if (status == 204) "" else path).toResponseBody()).build()
    }.build()
    try {
        val builder = Retrofit.Builder().baseUrl("https://example.invalid/api/")
            .client(client).addConverterFactory(converter)
        val retrofit = builder.build()
        val api = retrofit.create(FeedApi::class.java)
        check(converter.resolutions.get() == 0)
        val a = api.item(7, null)
        val b = api.item(8, "hi there")
        check(a !== b && a.request().url.query == null)
        check(b.request().url.queryParameter("q") == "hi there")
        check(a.execute().body() == "/api/items/7" && b.execute().body() == "/api/items/8")
        check(converter.resolutions.get() == 1 && converter.conversions.get() == 2)
        val lazy = retrofit.create(BadApi::class.java)
        check(runCatching { lazy.missingAnnotation() }.exceptionOrNull() is IllegalArgumentException)
        check(runCatching { builder.validateEagerly(true).build().create(BadApi::class.java) }
            .exceptionOrNull() is IllegalArgumentException)
        val inherited = builder.build().create(InheritedBadApi::class.java)
        check(runCatching { inherited.missingAnnotation() }.exceptionOrNull() is IllegalArgumentException)
        println("46 OK  同方法只解析一次；直接声明与继承的错误方法在 eager 下失败时机不同")
        cancelBeforeCallback(client)
        withTimeout(10_000) {
            val error = runCatching { api.missing() }.exceptionOrNull()
            check(error is HttpException && error.code() == 404)
            error.response()?.errorBody()?.close()
            val status = api.status()
            check(status.code() == 404 && status.errorBody()?.string() == "/api/missing")
            check(runCatching { api.empty() }.exceptionOrNull() is NullPointerException)
            api.noContent()
            val empty = api.emptyResponse()
            check(empty.code() == 204 && empty.body() == null)
            check(converter.conversions.get() == 2)
            println("47 OK  204 与 404 不调用普通成功转换器；Path 和 Query 绑定正确")
            val job = launch { api.slow(); error("late response delivered") }
            val call = slowCall.await()
            check(!call.isCanceled())
            job.cancelAndJoin()
            check(call.isCanceled())
            val idle = CompletableDeferred<Unit>()
            client.dispatcher.idleCallback = Runnable { idle.complete(Unit) }
            go.countDown()
            idle.await()
            println("48 OK  suspend T、Response、Unit 与取消到 OkHttp 的传播")
        }
    } finally {
        go.countDown()
        client.dispatcher.executorService.shutdown()
    }
}
