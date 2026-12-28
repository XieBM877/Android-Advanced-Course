# 阅读路线｜先追一个问题，再读一组类

这是按依赖排序的 32 课核心路线，不是依赖升级清单。每行的最后一栏是**你的验收标准**，不是已打卡记录。先学会在一条线程上追值，再追跨线程、跨进程和跨生命周期的所有权，最后把它们放回同一个页面。

**节奏建议**：每周四课，共八周，每课约 60–90 分钟。先花 5 分钟写预测，25 分钟跟源码，15 分钟手推失败路径，15 分钟闭卷做题，余下时间验证。周末用一张空白纸复述：谁持有状态？哪一行改变它？什么时候不能再回调？答不出来先回对应课，不必整周重读。

**带着故障查阅**：主线程卡顿走 08 → 09 → 12 → 14；网络请求重复走 15 → 16 → 17 → 19 → 30；旋转丢数据走 07 → 20 → 22 → 23 → 25；后台同步冲突走 03 → 06 → 26 → 28 → 32。不熟悉原理时仍以顺序阅读为准。

## Java：对象属于谁，任务由谁执行

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 01 | [HashMap：原来的 key 为什么找不到了](lessons/01-hash-map.md) | 先从集合入手，能手算桶号、说明 equals 和 hashCode 契约 | [练习](exercises/01-hash-map.md) |
| 02 | [ThreadLocal：同一个 key，为什么读到别人的请求](lessons/02-thread-local.md) | 画出 Thread 到 value 的强弱引用图，解释线程复用 | [练习](exercises/02-thread-local.md) |
| 03 | [ThreadPoolExecutor：排队、拒绝与消失的异常](lessons/03-executor.md) | 用四个任务走完准入策略，读懂 FutureTask 终态 | [练习](exercises/03-executor.md) |

## Kotlin：从语法糖到可取消的异步状态

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 04 | [apply、let 与 lazy：谁返回谁，谁保存结果](lessons/04-kotlin-functions.md) | 分清接收者、调用次数和 JVM 的安全发布 | [练习](exercises/04-kotlin-functions.md) |
| 05 | [suspend：回调先到和后到为何都能继续](lessons/05-continuation.md) | 用返回值、挂起标记和 resumeWith 解释两种时序 | [练习](exercises/05-continuation.md) |
| 06 | [Job：一个子任务失败，谁要陪它结束](lessons/06-job.md) | 根据父子图推导取消、等待和异常传播 | [练习](exercises/06-job.md) |
| 07 | [Flow 与 StateFlow：为什么 UI 跳过了中间值](lessons/07-state-flow.md) | 区分冷流执行、相等合并、慢订阅者与事件 | [练习](exercises/07-state-flow.md) |

## Android Framework：消息、进程、窗口、组件

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 08 | [Handler：post 到底把什么交给了谁](lessons/08-handler.md) | 把 02 的线程局部变量接到真实主线程消息循环 | [练习](exercises/08-handler.md) |
| 09 | [MessageQueue 与 Choreographer：到点为何还不跑](lessons/09-message-queue.md) | 手推同步屏障、异步消息、帧调度的先后顺序 | [练习](exercises/09-message-queue.md) |
| 10 | [Binder：看似普通的方法调用在哪里换了进程](lessons/10-binder.md) | 辨认本地分支、Proxy、Stub 和线程切换边界 | [练习](exercises/10-binder.md) |
| 11 | [ActivityThread：从进程绑定到 Activity.onCreate](lessons/11-activity.md) | 区分冷启动、事务投递、实例创建和生命周期回调 | [练习](exercises/11-activity.md) |
| 12 | [ViewRootImpl：从 requestLayout 到一帧](lessons/12-view-root.md) | 找到合帧点，区分测量、布局、绘制与真正呈现 | [练习](exercises/12-view-root.md) |
| 13 | [ViewGroup：孩子为什么收到 CANCEL](lessons/13-touch.md) | 沿一次手势跟踪 TouchTarget、拦截和坐标系 | [练习](exercises/13-touch.md) |
| 14 | [Service、BroadcastReceiver、ContentProvider：谁在主线程](lessons/14-components.md) | 比较三种入口，定位阻塞与生命周期责任 | [练习](exercises/14-components.md) |

## OkHttp：一次业务调用可能产生几次网络交换

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 15 | [RealCall 与 Dispatcher：第六个请求去哪了](lessons/15-real-call.md) | 把 03 的线程池和 OkHttp 自己的准入名额分开 | [练习](exercises/15-real-call.md) |
| 16 | [Interceptor：为什么请求与响应的日志是反序](lessons/16-interceptors.md) | 画出嵌套栈，推导短路、重复 proceed 和边界 | [练习](exercises/16-interceptors.md) |
| 17 | [Retry、重定向与 HTTP 缓存：一次调用的多条路](lessons/17-retry-cache.md) | 手推 302、缓存直返、条件请求 304 和重放限制 | [练习](exercises/17-retry-cache.md) |
| 18 | [连接池与 ResponseBody：谁让连接回到可用状态](lessons/18-connection.md) | 区分 Call、Exchange、Connection、流与关闭责任 | [练习](exercises/18-connection.md) |

## Jetpack：从页面所有权到 UI、数据与后台工作

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 19 | [LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](lessons/19-lifecycle.md) | 把 06、07 的协程图接到生命周期状态机 | [练习](exercises/19-lifecycle.md) |
| 20 | [ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](lessons/20-view-model.md) | 用 owner、store、key、恢复快照解释身份 | [练习](exercises/20-view-model.md) |
| 21 | [LiveData：连续 postValue 为什么少通知一次](lessons/21-live-data.md) | 手推待发槽、版本号、活跃门槛和重入 | [练习](exercises/21-live-data.md) |
| 22 | [Fragment 与 Activity Result：页面还在，View 怎么没了](lessons/22-fragment.md) | 拆分两个 owner，定位结果交付和清理点 | [练习](exercises/22-fragment.md) |
| 23 | [Navigation：同一目的地为何有两个 ViewModel](lessons/23-navigation.md) | 按 back stack entry 判断复用、弹栈与保存 | [练习](exercises/23-navigation.md) |
| 24 | [RecyclerView：复用的到底是什么](lessons/24-recycler.md) | 区分缓存命中、重新绑定和异步 diff 过期 | [练习](exercises/24-recycler.md) |
| 25 | [Room：一次写入怎样让查询 Flow 更新](lessons/25-room.md) | 追踪事务提交、失效通知与重新查询 | [练习](exercises/25-room.md) |
| 26 | [DataStore：两个并发加一为什么能变成二](lessons/26-datastore.md) | 拆开排队、读改写、持久化和调用方恢复 | [练习](exercises/26-datastore.md) |
| 27 | [Paging 3：刷新为什么不是加载下一页](lessons/27-paging.md) | 区分 generation、loadKey、失效和 retry | [练习](exercises/27-paging.md) |
| 28 | [WorkManager：持久任务为何不是定时器](lessons/28-work.md) | 追踪入库、调度、抢占执行资格和退避 | [练习](exercises/28-work.md) |
| 29 | [Compose：改了数据为什么没有重组](lessons/29-compose-state.md) | 读快照策略、读取依赖与重组调度 | [练习](exercises/29-compose-state.md) |
| 30 | [Compose：LaunchedEffect 为什么又发请求](lessons/30-compose-effects.md) | 沿组合身份、key 与遗忘回调管理副作用 | [练习](exercises/30-compose-effects.md) |
| 31 | [Hilt 与 AndroidX：Factory 在哪里接手创建](lessons/31-hilt.md) | 区分 Dagger 组件作用域和 ViewModelStore 身份 | [练习](exercises/31-hilt.md) |

## 综合实战：把源码变成排障方法

| 课 | 讲义 | 读完能做什么 | 自测 |
|---|---|---|---|
| 32 | [列表页：慢请求、旋转、重试与过期响应](lessons/32-feed.md) | 合并 07、15、18、19、20、25、30，设计验证矩阵 | [练习](exercises/32-feed.md) |

## 分段验收与专题边界

- 01–07：脱离 Android 在 JVM 运行 [实验](labs/README.md)，解释为什么 `suspend`、`volatile`、切线程互不等价。
- 08–14：给一次点击画泳道图。蓝笔标同步栈，红笔标队列或 IPC，圈出可能错过一帧的位置。此处看应用进程的 Framework Java 层，不冒充已逐行走通 system_server、Binder driver、SurfaceFlinger 或 ART。
- 15–18：画一次有缓存验证的请求，分别统计 Call、应用拦截器、网络拦截器和响应体的次数与责任。
- 19–31：分别用 View 和 Compose 描述“可见才收集、离开后如何恢复”。Hilt 是 Dagger 与 Android 的集成，非 AndroidX 全部实现。选取的库各有独立版本，不能直接拼成一个应用的依赖清单。
- 32：先独立设计一个能稳定触发旧响应覆盖的输入，再核对业务不变量。只背类名不算通过。

## 第二轮专题顺序（规划，未计入 32 课）

第一轮解决常用架构问题，不是所有 AndroidX artifact 的逐行解析。第二轮先补语言和系统边界，再按项目选择 Jetpack 专题。每组都是待精读方向；开始时先固定对应版本，不把这里的入口名当成已核对的源码摘录。

| 顺序 | 前置课 | 接下来读什么 | 用什么问题验收 |
|---|---|---|---|
| A | 01–03 | Java 泛型擦除、反射、JMM、volatile、CAS、AQS 与 ReentrantLock | 为何看到新值不保证复合修改不丢？一把锁如何交接等待者？ |
| B | 04–07 | Kotlin 的 JVM 签名、默认参数、扩展、inline、状态机字节码、Channel 与 SharedFlow | 反编译一个 Java 调 Kotlin 的用例，给单次回调和连续回调各选一种桥接方式 |
| C | 08–14 | 用同一 AOSP tag 补 Zygote、AMS/ATMS、WMS、Binder native、ANR 与输入渲染链 | 把一次冷启动跨进程接回第 11 课；从 trace 区分调度等待、锁等待、渲染慢 |
| D | 15–18 | Okio、DNS、连接建立、HTTP/2 流与 OkHttp 5.x 对照 | 同一业务用例在两版分别定位，区分排队、连接、读写超时 |
| E | 11、12、14 | Core KTX、AppCompatDelegate、App Startup、Initializer、Benchmark | 找出一次自动初始化发生在何时，做关闭它前后的冷启动对照 |
| F | 19–24 | SavedStateRegistry、Activity Result 自定义 Contract、ViewBinding、Data Binding、Lifecycle 测试 | 对比两种 binding 的生成代码，验证旧 View 不再收到通知 |
| G | 23、29、30 | Compose 编译产物、Layout、Lazy 列表、Navigation 3 与多窗口状态 | 改活跃窗口、重排列表、恢复栈分别检查身份与状态归属 |
| H | 25–28 | Room migration、Paging RemoteMediator、WorkManager 链与约束测试 | 在进程重建、翻页中断、重复同步后验证数据库仍然一致 |
| I | 19、28–30 | 按场景选 CameraX、Media3、WindowManager、Glance、Wear、Car、TV 等 | 任选一个真实资源，追到绑定、暂停、恢复、最终释放的完整闭环 |

[回到入口](README.md) · [版本与证据](SOURCES.md) · [六项原则](DESIGN.md)
