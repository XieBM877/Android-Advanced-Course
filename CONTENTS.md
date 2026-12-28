# Android 源码精读 · 内容目录

[学习入口](README.md) · [学习计划与验收](ROADMAP.md) · [版本证据](SOURCES.md) · [实验](labs/README.md) · [六项原则](DESIGN.md)

**按下表自上而下读，不要按文件名排序。** 第一列是实际学习步数，第二列是稳定课号。原 01–32 课不改名，新 33–64 课按依赖插回。每课先看时序图，再查关键行，独立答题后从题面进入解析。图用 Mermaid 表达典型分支，不支持图形渲染的编辑器仍有紧邻的文字链。

```mermaid
flowchart TD
    A[Java 并发与内存模型] --> B[Kotlin 编译与调度]
    B --> C[Framework 消息与进程]
    C --> D[网络协议和 Retrofit]
    C --> E[Jetpack 所有权与状态]
    D --> F[数据一致性与重试]
    E --> F
    E --> G[Compose 和性能评估]
    G --> H[资源与设备专题]
    F --> I[架构评审与回滚]
    H --> I
```

**直接定位**：[CHM 读写](lessons/33-chm.md) · [协作扩容](lessons/34-chm-transfer.md) · [Linux 等待与唤醒](lessons/39-native-poll.md) · [Android 17 DeliQueue](lessons/40-deliqueue.md) · [防丢唤醒](lessons/41-wake-race.md) · [Retrofit 代理](lessons/46-retrofit.md) · [资深综合题](lessons/64-senior.md)

## 1 · Java · 并发容器与内存模型

两条线程同时更新同一个 key，哪一步决定胜负？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 01 | 01 | [HashMap：碰撞、树化、扩容与消失的 key](lessons/01-hash-map.md) | [练习](exercises/01-hash-map.md) |
| 02 | 33 | [ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](lessons/33-chm.md) | [练习](exercises/33-chm.md) |
| 03 | 34 | [ConcurrentHashMap 扩容与计算：迁移时读者去哪找](lessons/34-chm-transfer.md) | [练习](exercises/34-chm-transfer.md) |
| 04 | 02 | [ThreadLocal：同一个 key，为什么读到别人的请求](lessons/02-thread-local.md) | [练习](exercises/02-thread-local.md) |
| 05 | 03 | [ThreadPoolExecutor：排队、拒绝与消失的异常](lessons/03-executor.md) | [练习](exercises/03-executor.md) |
| 06 | 35 | [JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](lessons/35-jmm-aqs.md) | [练习](exercises/35-jmm-aqs.md) |

## 2 · Kotlin · 从 JVM 到调度器

一个挂起点谁有权恢复，谁有权取消？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 07 | 04 | [apply、let 与 lazy：谁返回谁，谁保存结果](lessons/04-kotlin-functions.md) | [练习](exercises/04-kotlin-functions.md) |
| 08 | 05 | [suspend：回调先到和后到为何都能继续](lessons/05-continuation.md) | [练习](exercises/05-continuation.md) |
| 09 | 36 | [Java 反射与 Kotlin 字节码：泛型去哪了](lessons/36-jvm-abi.md) | [练习](exercises/36-jvm-abi.md) |
| 10 | 06 | [Job：一个子任务失败，谁要陪它结束](lessons/06-job.md) | [练习](exercises/06-job.md) |
| 11 | 07 | [Flow 与 StateFlow：为什么 UI 跳过了中间值](lessons/07-state-flow.md) | [练习](exercises/07-state-flow.md) |
| 12 | 37 | [Channel 与 SharedFlow：发成功怎么还能丢](lessons/37-channel.md) | [练习](exercises/37-channel.md) |
| 13 | 38 | [withContext 与 Main.immediate：在哪个栈恢复](lessons/38-dispatcher.md) | [练习](exercises/38-dispatcher.md) |

## 3 · Framework · 主线程、Linux、IPC 与窗口

把一次输入迟到分解为排队、唤醒、调度、执行和呈现。

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 14 | 08 | [Handler：post 到底把什么交给了谁](lessons/08-handler.md) | [练习](exercises/08-handler.md) |
| 15 | 09 | [MessageQueue 与 Choreographer：到点为何还不跑](lessons/09-message-queue.md) | [练习](exercises/09-message-queue.md) |
| 16 | 39 | [nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](lessons/39-native-poll.md) | [练习](exercises/39-native-poll.md) |
| 17 | 40 | [Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](lessons/40-deliqueue.md) | [练习](exercises/40-deliqueue.md) |
| 18 | 41 | [DeliQueue 的睡眠握手：如何避免丢唤醒](lessons/41-wake-race.md) | [练习](exercises/41-wake-race.md) |
| 19 | 10 | [Binder：看似普通的方法调用在哪里换了进程](lessons/10-binder.md) | [练习](exercises/10-binder.md) |
| 20 | 44 | [Binder native 与驱动：请求怎样等到 reply](lessons/44-binder-driver.md) | [练习](exercises/44-binder-driver.md) |
| 21 | 11 | [ActivityThread：从进程绑定到 Activity.onCreate](lessons/11-activity.md) | [练习](exercises/11-activity.md) |
| 22 | 42 | [Zygote、AMS、进程绑定：冷启动到底冷在哪](lessons/42-zygote.md) | [练习](exercises/42-zygote.md) |
| 23 | 43 | [ATMS 与 WMS：启动成功为什么还没有首帧](lessons/43-atms.md) | [练习](exercises/43-atms.md) |
| 24 | 12 | [ViewRootImpl：从 requestLayout 到一帧](lessons/12-view-root.md) | [练习](exercises/12-view-root.md) |
| 25 | 13 | [ViewGroup：孩子为什么收到 CANCEL](lessons/13-touch.md) | [练习](exercises/13-touch.md) |
| 26 | 14 | [Service、BroadcastReceiver、ContentProvider：谁在主线程](lessons/14-components.md) | [练习](exercises/14-components.md) |
| 27 | 45 | [InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](lessons/45-input-anr.md) | [练习](exercises/45-input-anr.md) |

## 4 · 网络 · OkHttp、Retrofit 与 Okio

一条接口声明如何变成若干次连接尝试与一次可取消的响应？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 28 | 15 | [RealCall 与 Dispatcher：第六个请求去哪了](lessons/15-real-call.md) | [练习](exercises/15-real-call.md) |
| 29 | 16 | [Interceptor：为什么请求与响应的日志是反序](lessons/16-interceptors.md) | [练习](exercises/16-interceptors.md) |
| 30 | 17 | [Retry、重定向与 HTTP 缓存：一次调用的多条路](lessons/17-retry-cache.md) | [练习](exercises/17-retry-cache.md) |
| 31 | 18 | [连接池与 ResponseBody：谁让连接回到可用状态](lessons/18-connection.md) | [练习](exercises/18-connection.md) |
| 32 | 46 | [Retrofit 动态代理：接口如何变成可执行方法](lessons/46-retrofit.md) | [练习](exercises/46-retrofit.md) |
| 33 | 47 | [Retrofit 的 Converter、CallAdapter 与 OkHttpCall](lessons/47-retrofit-call.md) | [练习](exercises/47-retrofit-call.md) |
| 34 | 48 | [Retrofit suspend：返回值、线程与取消](lessons/48-retrofit-suspend.md) | [练习](exercises/48-retrofit-suspend.md) |
| 35 | 49 | [Okio、DNS 与 TLS：首字节花在哪](lessons/49-okio.md) | [练习](exercises/49-okio.md) |
| 36 | 50 | [OkHttp 5 Fast Fallback 与 HTTP/2 流控](lessons/50-okhttp5.md) | [练习](exercises/50-okhttp5.md) |

## 5 · Jetpack · 页面、列表和绑定

旋转时谁还活着？哪个 key 找回哪个对象？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 37 | 19 | [LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](lessons/19-lifecycle.md) | [练习](exercises/19-lifecycle.md) |
| 38 | 20 | [ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](lessons/20-view-model.md) | [练习](exercises/20-view-model.md) |
| 39 | 21 | [LiveData：连续 postValue 为什么少通知一次](lessons/21-live-data.md) | [练习](exercises/21-live-data.md) |
| 40 | 22 | [Fragment 与 Activity Result：页面还在，View 怎么没了](lessons/22-fragment.md) | [练习](exercises/22-fragment.md) |
| 41 | 23 | [Navigation：同一目的地为何有两个 ViewModel](lessons/23-navigation.md) | [练习](exercises/23-navigation.md) |
| 42 | 24 | [RecyclerView：复用的到底是什么](lessons/24-recycler.md) | [练习](exercises/24-recycler.md) |
| 43 | 51 | [App Startup、AppCompat 与 Core KTX：启动隐形成本](lessons/51-startup.md) | [练习](exercises/51-startup.md) |
| 44 | 52 | [SavedStateRegistry、Activity Result 与 Lifecycle 测试](lessons/52-savedstate.md) | [练习](exercises/52-savedstate.md) |
| 45 | 53 | [View Binding 与 Data Binding：生成代码与重新绑定](lessons/53-binding.md) | [练习](exercises/53-binding.md) |

## 6 · 数据与后台 · 重试、迁移与一致性

离线、崩溃和重放后，业务状态还能自洽吗？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 46 | 25 | [Room：一次写入怎样让查询 Flow 更新](lessons/25-room.md) | [练习](exercises/25-room.md) |
| 47 | 26 | [DataStore：两个并发加一为什么能变成二](lessons/26-datastore.md) | [练习](exercises/26-datastore.md) |
| 48 | 27 | [Paging 3：刷新为什么不是加载下一页](lessons/27-paging.md) | [练习](exercises/27-paging.md) |
| 49 | 28 | [WorkManager：持久任务为何不是定时器](lessons/28-work.md) | [练习](exercises/28-work.md) |
| 50 | 56 | [Room migration：升级成功如何证明没有丢数据](lessons/56-migration.md) | [练习](exercises/56-migration.md) |
| 51 | 57 | [RemoteMediator：网络页与本地事实怎样一致](lessons/57-mediator.md) | [练习](exercises/57-mediator.md) |
| 52 | 58 | [WorkManager 链：依赖失败、约束与重复执行](lessons/58-work-chain.md) | [练习](exercises/58-work-chain.md) |

## 7 · 现代 UI · Compose、DI 与性能

重组、复用、布局、指标是否对应同一业务身份？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 53 | 29 | [Compose：改了数据为什么没有重组](lessons/29-compose-state.md) | [练习](exercises/29-compose-state.md) |
| 54 | 30 | [Compose：LaunchedEffect 为什么又发请求](lessons/30-compose-effects.md) | [练习](exercises/30-compose-effects.md) |
| 55 | 31 | [Hilt 与 AndroidX：Factory 在哪里接手创建](lessons/31-hilt.md) | [练习](exercises/31-hilt.md) |
| 56 | 54 | [Compose 编译边界、Layout 与 Lazy 列表](lessons/54-compose-layout.md) | [练习](exercises/54-compose-layout.md) |
| 57 | 55 | [Navigation 3、WindowManager 与多窗口](lessons/55-nav3.md) | [练习](exercises/55-nav3.md) |
| 58 | 59 | [Macrobenchmark、Perfetto 与内存：优化怎么验收](lessons/59-benchmark.md) | [练习](exercises/59-benchmark.md) |

## 8 · 专项 · 资源型与多设备应用

同一操作由不同宿主执行，谁拥有资源和最后释放权？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 59 | 60 | [CameraX：生命周期和硬件资源租约](lessons/60-camera.md) | [练习](exercises/60-camera.md) |
| 60 | 61 | [Media3：播放意图、实际播放与释放](lessons/61-media.md) | [练习](exercises/61-media.md) |
| 61 | 62 | [Glance 与 Wear：低功耗界面的更新预算](lessons/62-glance-wear.md) | [练习](exercises/62-glance-wear.md) |
| 62 | 63 | [Car App 与 TV：为什么触摸页面不能照搬](lessons/63-car-tv.md) | [练习](exercises/63-car-tv.md) |

## 9 · 资深实战 · 故障与架构评审

能否证明正确性，做受控实验，说明替代方案并设计回滚？

| 步 | 课号 | 讲义与时序图 | 闭卷 |
|---|---|---|---|
| 63 | 32 | [列表页：慢请求、旋转、重试与过期响应](lessons/32-feed.md) | [练习](exercises/32-feed.md) |
| 64 | 64 | [资深实战：为跨进程离线搜索做架构评审](lessons/64-senior.md) | [练习](exercises/64-senior.md) |
