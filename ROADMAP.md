# 阅读路线 · 从能复述代码到能负责上线

**[打开 64 课内容目录](CONTENTS.md)**。本页用于安排节奏和阶段验收，不是打卡记录。旧的第二轮 A–I 专题已分配到下列各阶段。已编写不等于你已经掌握，也不表示已跑过全部 Android 设备用例。

建议每周 4 课，共 16 周。每课先用 10 分钟不看源码画图，35 分钟跟两个关键分支，20 分钟做反例，15 分钟闭卷答题。复杂课可以分两天。每周至少交一份有原始数据的复盘，写清测试机、版本、输入、反例和仍无法排除的原因。

## 九个阶段

### 1 · Java · 并发容器与内存模型

**验收**：两条线程同时更新同一个 key，哪一步决定胜负？

- [01 · HashMap：碰撞、树化、扩容与消失的 key](lessons/01-hash-map.md)
- [33 · ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](lessons/33-chm.md)
- [34 · ConcurrentHashMap 扩容与计算：迁移时读者去哪找](lessons/34-chm-transfer.md)
- [02 · ThreadLocal：同一个 key，为什么读到别人的请求](lessons/02-thread-local.md)
- [03 · ThreadPoolExecutor：排队、拒绝与消失的异常](lessons/03-executor.md)
- [35 · JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](lessons/35-jmm-aqs.md)

### 2 · Kotlin · 从 JVM 到调度器

**验收**：一个挂起点谁有权恢复，谁有权取消？

- [04 · apply、let 与 lazy：谁返回谁，谁保存结果](lessons/04-kotlin-functions.md)
- [05 · suspend：回调先到和后到为何都能继续](lessons/05-continuation.md)
- [36 · Java 反射与 Kotlin 字节码：泛型去哪了](lessons/36-jvm-abi.md)
- [06 · Job：一个子任务失败，谁要陪它结束](lessons/06-job.md)
- [07 · Flow 与 StateFlow：为什么 UI 跳过了中间值](lessons/07-state-flow.md)
- [37 · Channel 与 SharedFlow：发成功怎么还能丢](lessons/37-channel.md)
- [38 · withContext 与 Main.immediate：在哪个栈恢复](lessons/38-dispatcher.md)

### 3 · Framework · 主线程、Linux、IPC 与窗口

**验收**：把一次输入迟到分解为排队、唤醒、调度、执行和呈现。

- [08 · Handler：post 到底把什么交给了谁](lessons/08-handler.md)
- [09 · MessageQueue 与 Choreographer：到点为何还不跑](lessons/09-message-queue.md)
- [39 · nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](lessons/39-native-poll.md)
- [40 · Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](lessons/40-deliqueue.md)
- [41 · DeliQueue 的睡眠握手：如何避免丢唤醒](lessons/41-wake-race.md)
- [10 · Binder：看似普通的方法调用在哪里换了进程](lessons/10-binder.md)
- [44 · Binder native 与驱动：请求怎样等到 reply](lessons/44-binder-driver.md)
- [11 · ActivityThread：从进程绑定到 Activity.onCreate](lessons/11-activity.md)
- [42 · Zygote、AMS、进程绑定：冷启动到底冷在哪](lessons/42-zygote.md)
- [43 · ATMS 与 WMS：启动成功为什么还没有首帧](lessons/43-atms.md)
- [12 · ViewRootImpl：从 requestLayout 到一帧](lessons/12-view-root.md)
- [13 · ViewGroup：孩子为什么收到 CANCEL](lessons/13-touch.md)
- [14 · Service、BroadcastReceiver、ContentProvider：谁在主线程](lessons/14-components.md)
- [45 · InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](lessons/45-input-anr.md)

### 4 · 网络 · OkHttp、Retrofit 与 Okio

**验收**：一条接口声明如何变成若干次连接尝试与一次可取消的响应？

- [15 · RealCall 与 Dispatcher：第六个请求去哪了](lessons/15-real-call.md)
- [16 · Interceptor：为什么请求与响应的日志是反序](lessons/16-interceptors.md)
- [17 · Retry、重定向与 HTTP 缓存：一次调用的多条路](lessons/17-retry-cache.md)
- [18 · 连接池与 ResponseBody：谁让连接回到可用状态](lessons/18-connection.md)
- [46 · Retrofit 动态代理：接口如何变成可执行方法](lessons/46-retrofit.md)
- [47 · Retrofit 的 Converter、CallAdapter 与 OkHttpCall](lessons/47-retrofit-call.md)
- [48 · Retrofit suspend：返回值、线程与取消](lessons/48-retrofit-suspend.md)
- [49 · Okio、DNS 与 TLS：首字节花在哪](lessons/49-okio.md)
- [50 · OkHttp 5 Fast Fallback 与 HTTP/2 流控](lessons/50-okhttp5.md)

### 5 · Jetpack · 页面、列表和绑定

**验收**：旋转时谁还活着？哪个 key 找回哪个对象？

- [19 · LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](lessons/19-lifecycle.md)
- [20 · ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](lessons/20-view-model.md)
- [21 · LiveData：连续 postValue 为什么少通知一次](lessons/21-live-data.md)
- [22 · Fragment 与 Activity Result：页面还在，View 怎么没了](lessons/22-fragment.md)
- [23 · Navigation：同一目的地为何有两个 ViewModel](lessons/23-navigation.md)
- [24 · RecyclerView：复用的到底是什么](lessons/24-recycler.md)
- [51 · App Startup、AppCompat 与 Core KTX：启动隐形成本](lessons/51-startup.md)
- [52 · SavedStateRegistry、Activity Result 与 Lifecycle 测试](lessons/52-savedstate.md)
- [53 · View Binding 与 Data Binding：生成代码与重新绑定](lessons/53-binding.md)

### 6 · 数据与后台 · 重试、迁移与一致性

**验收**：离线、崩溃和重放后，业务状态还能自洽吗？

- [25 · Room：一次写入怎样让查询 Flow 更新](lessons/25-room.md)
- [26 · DataStore：两个并发加一为什么能变成二](lessons/26-datastore.md)
- [27 · Paging 3：刷新为什么不是加载下一页](lessons/27-paging.md)
- [28 · WorkManager：持久任务为何不是定时器](lessons/28-work.md)
- [56 · Room migration：升级成功如何证明没有丢数据](lessons/56-migration.md)
- [57 · RemoteMediator：网络页与本地事实怎样一致](lessons/57-mediator.md)
- [58 · WorkManager 链：依赖失败、约束与重复执行](lessons/58-work-chain.md)

### 7 · 现代 UI · Compose、DI 与性能

**验收**：重组、复用、布局、指标是否对应同一业务身份？

- [29 · Compose：改了数据为什么没有重组](lessons/29-compose-state.md)
- [30 · Compose：LaunchedEffect 为什么又发请求](lessons/30-compose-effects.md)
- [31 · Hilt 与 AndroidX：Factory 在哪里接手创建](lessons/31-hilt.md)
- [54 · Compose 编译边界、Layout 与 Lazy 列表](lessons/54-compose-layout.md)
- [55 · Navigation 3、WindowManager 与多窗口](lessons/55-nav3.md)
- [59 · Macrobenchmark、Perfetto 与内存：优化怎么验收](lessons/59-benchmark.md)

### 8 · 专项 · 资源型与多设备应用

**验收**：同一操作由不同宿主执行，谁拥有资源和最后释放权？

- [60 · CameraX：生命周期和硬件资源租约](lessons/60-camera.md)
- [61 · Media3：播放意图、实际播放与释放](lessons/61-media.md)
- [62 · Glance 与 Wear：低功耗界面的更新预算](lessons/62-glance-wear.md)
- [63 · Car App 与 TV：为什么触摸页面不能照搬](lessons/63-car-tv.md)

### 9 · 资深实战 · 故障与架构评审

**验收**：能否证明正确性，做受控实验，说明替代方案并设计回滚？

- [32 · 列表页：慢请求、旋转、重试与过期响应](lessons/32-feed.md)
- [64 · 资深实战：为跨进程离线搜索做架构评审](lessons/64-senior.md)

## 用同一问题区分学习深度

| 主题 | 能解释实现 | 能设计反例 | 能负责上线 |
|---|---|---|---|
| CHM | 解释 CAS、桶锁与转发 | 两个冲突键、一次过期清理 | 对比热点与均匀负载的尾延迟，说明单飞失败策略 |
| Handler | 说清发布、选取与唤醒 | 写者抢先和 Looper 抢先各走一次 | 记录构建配置，用帧、CPU 和消息延迟判定收益 |
| Retrofit | 区分方法模型、Call、交换 | 404、204、取消和解析失败 | 给错误分类、敏感信息、幂等与升级做回归约束 |
| 离线写入 | 画出 Room 与 WorkManager 边界 | 注入提交后入队前终止 | 补扫、认证隔离、远端去重、迁移与止损 |

## 旧路线对照与边界

- A → 33–36；B → 36–38；C → 39–45；D → 46–50；E → 51、59；F → 52、53；G → 54、55；H → 56–58；I → 60–63。第 32、64 课收束到同一搜索页的两种复杂度。
- 重点是常用机制和可核实的代表路径，不等于穷举 AndroidX、ART、Linux 和厂商 ROM。对照版本的片段不应拼接为同一台机器的调用栈。Compose 编译器优化、特定设备 HAL、厂商图形实现仍要在实际产品构建上核对。
- [来源及恢复步骤](SOURCES.md) · [实验与未验证边界](labs/README.md) · [主提示词](agent.md)
