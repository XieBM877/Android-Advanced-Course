import java.io.IOException
import kotlinx.coroutines.suspendCancellableCoroutine
import okhttp3.*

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
