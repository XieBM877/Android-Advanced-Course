import kotlinx.coroutines.delay

interface ApiShape {
    suspend fun users(id: Long): List<String>
}

suspend fun direct() = delay(1)

suspend fun keepAcrossPause(seed: Int): Int {
    val before = seed * 2
    delay(1)
    return before + 1
}
