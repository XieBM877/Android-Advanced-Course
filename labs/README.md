# JVM、队列与 SQLite 实验｜用断言代替猜测

[课程入口](../README.md) · [源码版本](../SOURCES.md) · [Java 实验](JavaLab.java) · [Kotlin 实验](KotlinLab.kt) · [运行脚本](run.py)

在仓库根目录运行，需 Python 3.9+ 和可执行的 JDK 17+ `java`、`javac`。脚本在临时目录编译，退出自动清理，不写 SDK、不访问网络、不修改 Gradle 配置。每个 `OK` 都位于对应断言之后；编译失败、断言失败或超时都会令脚本非零退出。

```bash
python3 labs/run.py hashmap   # 只跑第 01 课，真实节点观察 + 7u 交错模型
python3 labs/run.py java      # 包括 hashmap，无第三方依赖
python3 labs/run.py kotlin    # 需要本机 Gradle 二进制缓存
python3 labs/run.py lifecycle # 真实 LifecycleRegistry、LiveData，手动控制回调队列
python3 labs/run.py abi       # 展示 javap -v，比较尾调用和真正要恢复的状态机
python3 labs/run.py retrofit  # 单独跑 Retrofit 3.0.0 集成实验，不访问网络
python3 labs/run.py           # 全部 JVM 组，含 AndroidX、ABI、Retrofit
python3 labs/queue_model.py   # Python：双堆交付与等待交错模型
python3 labs/feed_store.py    # Python：临时 SQLite 文件，故障与重开测试
python3 labs/linux_wake.py    # Linux + Python 3.10+；macOS 明确跳过
```

| 课 | 怎样控制输入 | 观察什么 |
|---|---|---|
| [01 · HashMap](HashMapLab.java) | 改键、同 hash 不同键、强制拆桶、控制树化与删除顺序、固定 7u 迁移交错 | 看当前查询与保存 hash 的差别、16→32 的两条链、7 与 6 分别保留树和退回链、成环后有限步访问 |
| [02](../lessons/02-thread-local.md) | 单 worker 排序执行四个任务 | 同线程 remove 前后值为何不同 |
| [03](../lessons/03-executor.md) | 用 CountDownLatch 让执行中的任务不能结束，再分别更换拒绝策略 | 队列中的 B、D 被拒、Future 异常、调用者代跑和静默丢弃后未完成的 Future |
| [04](../lessons/04-kotlin-functions.md) | 让首次 lazy 初始化抛错 | 三次读属性不等于三次执行初始化器 |
| [05](../lessons/05-continuation.md) | 第一次同步 resume，第二次由外部显式 resume | `outside` 出现在两次结果之间 |
| [06](../lessons/06-job.md) | 一个子任务先挂起，另一个失败 | 清理发生在普通 scope 抛出前；监督分支保留兄弟结果 |
| [07](../lessons/07-state-flow.md) | 订阅者在 A 等待，写入 B、A、C 后放行 | 读到 A、C；不能从 UI 日志反推只写过两次 |
| [15](../lessons/15-real-call.md) · [16](../lessons/16-interceptors.md) · [17](../lessons/17-retry-cache.md) | 分别用本地末端拦截器、关闭的 executor、强制只读缓存策略 | running/queued、嵌套返回、拒绝通知的真实线程，以及无网络交换时的本地 504 |
| [19、21](LifecycleLab.java) | 在 A 的 ON_START 内添加 B；再交换两个 LiveData 观察者注册顺序；手动放行 post | 检验注册追赶、逆序下降、重入分发和 post 待发槽覆盖，区分四份日志 |
| [32 · 回调](FeedBridge.kt) | 用本地应用拦截器制造 200、503、I/O 失败和阻塞中的 Call | 核对讲义桥接代码与实验文件一致，再验证结果、异常、取消后 `Call.isCanceled()` 和调度器恢复空闲 |
| [32 · 提交](../lessons/32-feed.md) | 让 A、B、A 的结果倒序到达 | 只比较 query 的错误和版本校验的差异；只是串行模型，不是真实 DB 事务 |
| [33–34](JavaLab.java) | 用 CyclicBarrier 强制两条线程先读取旧值，再分别写入 | 裸 get/put 的结果 1 对照 merge 的 2；抛错后再 compute 及条件删除 |
| [35](../lessons/35-jmm-aqs.md) | 同一线程锁两次，另一个 worker 在每次解锁后试一次 | 两次 tryLock 分别失败、成功；这验证重入计数，不是 AQS 所有调度交错的证明 |
| [36](AbiLab.kt) | 同一编译器编译带泛型的挂起接口、直接尾调用和跨挂起点的局部量 | javap 检查 Signature、Continuation、tableswitch 和 throwOnFailure；字段和指令可能随版本变化 |
| [37](../lessons/37-channel.md) | 先装满再关闭 Channel，与无订阅者的 SharedFlow 比较 | 临时拒绝、已关闭、排空与不保留历史 |
| [39](linux_wake.py) | 先 write 四次再等，然后跨线程写一次 | 普通 eventfd 的计数、可读就绪和消费后清空；不是在手机上执行 nativePollOnce |
| [40–41](queue_model.py) | 用最小堆控制屏障，枚举一次读者三步、一次写者两步的所有保序交错 | 布尔模型出现一次漏通知，版本模型在这 10 种交错下没有；不覆盖多写者内存序或完整退出协议 |
| [46–48](RetrofitLab.kt) | 真实代理、转换工厂、本地拦截器、可手动放行的 executor | 检查声明与继承的 eager 差异、204、404、转换后的取消、挂起取消传播，未经过 DNS/TCP/TLS |
| [49](../lessons/49-okio.md) | 使用 ForwardingSource 包装 6 字节再调用 buffer，分别请求 8 字节 | 同样遇到 EOF 时，request、require 与 readFully 对字节所有权的影响 |
| [57、64](feed_store.py) | 更新游标后注入异常，重开数据库，模拟两次追加竞争同一游标并重放待办 | 拒绝旧会话、旧代次、旧游标和同号异载荷；用字典模拟幂等服务，不是远端系统测试 |

**HashMap 环境**：第 01 课用单独的 JVM 运行，不装入第三方 JAR。运行器仅对这一子进程传入 `--add-opens=java.base/java.util=ALL-UNNAMED`，以便只读观察 `table`、`threshold` 和节点链接，不更改全局 JDK 配置。实验依赖本机 OpenJDK 风格内部布局，不是 Android 应用开发方案。直接删除导致退化的节点数是观测值，不是跨版本断言。最后的两个 `Transfer` 共用两个教学节点，严格控制操作次序，不运行真实死循环。可对照 [第 01 课](../lessons/01-hash-map.md) 的指针表。

**Kotlin 环境**：从 `GRADLE_USER_HOME`（默认 `~/.gradle`）取 `caches/modules-2/files-2.1` 中的现有 JAR。编译器使用 `kotlin-compiler-embeddable:2.1.10` 及脚本 `COMPILER` 列出的依赖；程序运行用 stdlib 2.1.10、kotlinx-coroutines-core-jvm 1.10.2、OkHttp 4.10.0、Okio JVM 3.0.0。编译器进程和程序进程的 classpath 分开，不能把编译器依赖的旧协程库误当作实验版本。若缺包，脚本报告缺失坐标；`-sources.jar` 是阅读材料，不能替代可执行 JAR。

**AndroidX 实验边界**：用 Gradle 缓存里 `lifecycle-livedata-core`、`lifecycle-runtime-android`、`lifecycle-common-jvm` 2.8.7，Arch Core `core-common`、`core-runtime` 2.2.0，`annotation-jvm` 1.9.1，以及前述 stdlib 和协程运行库。运行器只在临时目录展开 AAR 内指定的 `classes.jar`。实验用隔离 JVM 内的 `ArchTaskExecutor` delegate 替换 Android 主线程投递机制，**不立即执行**排队任务；否则会把 `postValue` 合并窗口抹掉。对照的是库的同步状态机，不是实际设备上的 Looper 或 Activity 生命周期。

**Retrofit 实验单独运行**：使用 Retrofit 3.0.0、OkHttp 4.12.0、Okio JVM 3.9.0，与原来的 4.10.0 实验分 classpath。若本地缺 `.sources/retrofit-3.0.0.jar`，用 `python3 tools/restore_sources.py --retrofit-lab` 先查看缺失清单；确需下载时加 `--download`，它还会补齐缺失的课程源码，不会安装编译器或填充 Gradle 的二进制缓存。运行脚本会检查 Retrofit JAR 的 SHA-256。

**验证边界**：Python 实验用标准库，按普通模式运行，不要用 `-O` 关闭断言。真实网络、Android 组件生命周期、系统帧、Room 多进程、WorkManager 调度与 Compose 重组需要对应的测试环境。设备断点和预期顺序是复现实验说明，不是本次测试日志。
