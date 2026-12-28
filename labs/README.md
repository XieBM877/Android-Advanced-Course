# JVM 实验｜用断言代替猜测

[课程入口](../README.md) · [源码版本](../SOURCES.md) · [Java 实验](JavaLab.java) · [Kotlin 实验](KotlinLab.kt) · [运行脚本](run.py)

在仓库根目录运行，需 Python 3.9+ 和可执行的 JDK 17+ `java`、`javac`。脚本在临时目录编译，退出自动清理，不写 SDK、不访问网络、不修改 Gradle 配置。每个 `OK` 都位于对应断言之后；编译失败、断言失败或超时都会令脚本非零退出。

```bash
python3 labs/run.py java      # 无第三方依赖
python3 labs/run.py kotlin    # 需要本机 Gradle 二进制缓存
python3 labs/run.py           # 两组一起运行
```

| 课 | 怎样控制输入 | 观察什么 |
|---|---|---|
| [01](../lessons/01-hash-map.md) | 把 key 的 id 从 1 改为 17，再改回 | 节点数与 get 是否一致；刻意违反可变键使用前提 |
| [02](../lessons/02-thread-local.md) | 单 worker 排序执行四个任务 | 同线程 remove 前后值为何不同 |
| [03](../lessons/03-executor.md) | 用 CountDownLatch 让执行中的任务不能结束 | 队列中的 B、池大小、D 被拒和 Future 异常 |
| [04](../lessons/04-kotlin-functions.md) | 让首次 lazy 初始化抛错 | 三次读属性不等于三次执行初始化器 |
| [05](../lessons/05-continuation.md) | 第一次同步 resume，第二次由外部显式 resume | `outside` 出现在两次结果之间 |
| [06](../lessons/06-job.md) | 一个子任务先挂起，另一个失败 | 清理发生在普通 scope 抛出前；监督分支保留兄弟结果 |
| [07](../lessons/07-state-flow.md) | 订阅者在 A 等待，写入 B、A、C 后放行 | 读到 A、C；不能从 UI 日志反推只写过两次 |
| [15](../lessons/15-real-call.md) · [16](../lessons/16-interceptors.md) | 真实 OkHttp 进入自定义末端后等待，第二个请求同 host | running/queued、单次 Call、按栈反向退出；末端直接造响应，不连接服务器 |
| [32 · 回调](FeedBridge.kt) | 用本地应用拦截器制造 200、503、I/O 失败和阻塞中的 Call | 核对讲义桥接代码与实验文件一致，再验证结果、异常、取消后 `Call.isCanceled()` 和调度器恢复空闲 |
| [32 · 提交](../lessons/32-feed.md) | 让 A、B、A 的结果倒序到达 | 只比较 query 的错误和版本校验的差异；只是串行模型，不是真实 DB 事务 |

**Kotlin 环境**：从 `GRADLE_USER_HOME`（默认 `~/.gradle`）取 `caches/modules-2/files-2.1` 中的现有 JAR。编译器使用 `kotlin-compiler-embeddable:2.1.10` 及脚本 `COMPILER` 列出的依赖；程序运行用 stdlib 2.1.10、kotlinx-coroutines-core-jvm 1.10.2、OkHttp 4.10.0、Okio JVM 3.0.0。编译器进程和程序进程的 classpath 分开，不能把编译器依赖的旧协程库误当作实验版本。若缺包，脚本报告缺失坐标；`-sources.jar` 是阅读材料，不能替代可执行 JAR。

**没有验证的部分**：真实网络、Android 组件生命周期、系统帧、SQLite、WorkManager 调度与 Compose 重组需要对应的测试环境。讲义的设备断点和预期顺序是复现实验说明，不是本次测试日志。
