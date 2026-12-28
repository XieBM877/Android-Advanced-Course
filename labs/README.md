# JVM、队列与 SQLite 实验｜用断言代替猜测

[课程入口](../README.md) · [源码版本](../SOURCES.md) · [Java 实验](JavaLab.java) · [Kotlin 实验](KotlinLab.kt) · [运行脚本](run.py)

在仓库根目录运行，需 Python 3.9+ 和可执行的 JDK 17+ `java`、`javac`。脚本在临时目录编译，退出自动清理，不写 SDK、不访问网络、不修改 Gradle 配置。每个 `OK` 都位于对应断言之后；编译失败、断言失败或超时都会令脚本非零退出。

```bash
python3 labs/run.py java      # 无第三方依赖
python3 labs/run.py kotlin    # 需要本机 Gradle 二进制缓存
python3 labs/run.py abi       # 展示 javap -v，比较尾调用和真正要恢复的状态机
python3 labs/run.py retrofit  # 单独跑 Retrofit 3.0.0 集成实验，不访问网络
python3 labs/run.py           # 运行 Java、Kotlin、ABI 和 Retrofit 四组
python3 labs/queue_model.py   # Python：双堆交付与等待交错模型
python3 labs/feed_store.py    # Python：临时 SQLite 文件，故障与重开测试
python3 labs/linux_wake.py    # Linux + Python 3.10+；macOS 明确跳过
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
| [33–34](JavaLab.java) | 用 CyclicBarrier 强制两条线程先读取旧值，再分别写入 | 裸 get/put 的结果 1 对照 merge 的 2；抛错后再 compute 及条件删除 |
| [36](AbiLab.kt) | 同一编译器编译带泛型的挂起接口、直接尾调用和跨挂起点的局部量 | javap 检查 Signature、Continuation、tableswitch 和 throwOnFailure；字段和指令可能随版本变化 |
| [39](linux_wake.py) | 先 write 四次再等，然后跨线程写一次 | 普通 eventfd 的计数、可读就绪和消费后清空；不是在手机上执行 nativePollOnce |
| [40–41](queue_model.py) | 用最小堆控制屏障，枚举一次读者三步、一次写者两步的所有保序交错 | 布尔模型出现一次漏通知，版本模型在这 10 种交错下没有；不覆盖多写者内存序或完整退出协议 |
| [46–48](RetrofitLab.kt) | 真实代理、转换工厂和 OkHttp 末端本地拦截器，响应分别为 200、204、404，另卡住一次请求 | 检查方法复用、参数、声明错误时机、空体和取消传播，未经过 DNS/TCP/TLS |
| [64](feed_store.py) | 在更新游标与更新记录之间抛错，之后关闭重开数据库，重复发送同一条 outbox | 验证本地回滚、拒绝旧 session、过期版本和重放；用字典模拟幂等服务，不是远端系统测试 |

**Kotlin 环境**：从 `GRADLE_USER_HOME`（默认 `~/.gradle`）取 `caches/modules-2/files-2.1` 中的现有 JAR。编译器使用 `kotlin-compiler-embeddable:2.1.10` 及脚本 `COMPILER` 列出的依赖；程序运行用 stdlib 2.1.10、kotlinx-coroutines-core-jvm 1.10.2、OkHttp 4.10.0、Okio JVM 3.0.0。编译器进程和程序进程的 classpath 分开，不能把编译器依赖的旧协程库误当作实验版本。若缺包，脚本报告缺失坐标；`-sources.jar` 是阅读材料，不能替代可执行 JAR。

**Retrofit 实验单独运行**：使用 Retrofit 3.0.0、OkHttp 4.12.0、Okio JVM 3.9.0，与原来的 4.10.0 实验分 classpath。若本地缺 `.sources/retrofit-3.0.0.jar`，用 `python3 tools/restore_sources.py --retrofit-lab` 先查看缺失清单；确需下载时加 `--download`，它还会补齐缺失的课程源码，不会安装编译器或填充 Gradle 的二进制缓存。运行脚本会检查 Retrofit JAR 的 SHA-256。

**验证边界**：Python 实验用标准库，按普通模式运行，不要用 `-O` 关闭断言。真实网络、Android 组件生命周期、系统帧、Room 多进程、WorkManager 调度与 Compose 重组需要对应的测试环境。设备断点和预期顺序是复现实验说明，不是本次测试日志。
