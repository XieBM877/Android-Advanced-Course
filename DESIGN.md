# 六项设计原则：把“这是某某模式”变成可以检查的判断

[回到入口](README.md) · [综合案例](lessons/32-feed.md)

本仓库的“六项”采用 **SOLID 五项 + Law of Demeter**。也有材料将组合复用单列；本课程仍讨论组合和继承的取舍，但不拿它替换第六项。模式描述一组角色如何合作，原则帮助判断这种合作是否值得。代码里出现 `Factory`、`Observer` 或 `Strategy` 这个词，都不保证设计一定合适。

## 用同一处坏味道来练习

假设 Activity 同时建 OkHttpClient、拼 URL、解析 JSON、写库并操作 RecyclerView。加个“本地收藏”要碰网络，改个接口字段又要碰 Activity。下面是教学用边界划分，不是库源码。

```kotlin
// 展示层只需要按查询观察快照，不需要知道 SQLite 表名。
interface FeedReader {
    fun rows(query: String): Flow<List<Row>>
}

// 刷新协议明确：按 token 尝试更新，过时是合法结果，不是网络异常。
interface FeedRefresh {
    suspend fun refresh(token: Token): Commit
}

class RefreshFeed(private val remote: RemoteFeed, private val store: FeedStore) : FeedRefresh {
    override suspend fun refresh(token: Token): Commit {
        val rows = remote.fetch(token.query) // 网络失败不能冒充成功的空列表
        return store.commitIfCurrent(token, rows) // 核对与写入属于同一存储事务
    }
}
```

### 1. SRP · Single Responsibility Principle

问“**哪种变化会迫使这里修改**”，而非数方法。接口字段改名由网络映射处理，旧数据能否落库由存储策略处理，颜色与排版由 UI 处理。若只把 Activity 的 300 行复制到一个 `Utils`，这些变化仍绑在一起。见 [Handler、队列与 Looper 的分工](lessons/08-handler.md)。

### 2. OCP · Open/Closed Principle

找一个**已经出现且会再次变化的点**。例如计时和鉴权都要包裹网络调用，新增应用拦截器比修改 RealCall 的循环更易维护。不能为任意一个 `if` 都造扩展系统；顺序本身是行为，必须测试。见 [Interceptor](lessons/16-interceptors.md)。

### 3. LSP · Liskov Substitution Principle

看调用方在替换后能否继续依赖原承诺。若 `commitIfCurrent` 约定“返回成功即本地已提交”，假实现只把写入放到队列就返回成功，即使签名相同也不可替换。可把真实现和替身都跑同一组契约测试：过时代必须拒绝、失败不可发布半成品、成功后读取一致。见 [DataStore](lessons/26-datastore.md)。

### 4. ISP · Interface Segregation Principle

按调用者需要的能力拆，不是每个方法都建接口。只渲染的卡片拿 `FeedReader`，下拉刷新入口才拿 `FeedRefresh`，两者可以由同一个仓库实现。只提供只读视图不代表内部元素也不可变。见 [StateFlow](lessons/07-state-flow.md)。

### 5. DIP · Dependency Inversion Principle

高层定义业务需要的能力，低层实现细节。业务规则依赖 `FeedStore.commitIfCurrent`，不是依赖 `RoomDatabase` 的具体事务对象。DI 是怎么把对象交进来的技术，DIP 是依赖方向；把具体数据库通过构造器注入依然可能耦合很重。Java 的接口加构造器同样能做到，不必先装 Hilt。见 [Hilt Factory](lessons/31-hilt.md)。

### 6. LoD · Law of Demeter

不要让 UI 知道 `vm.repo.client.dispatcher` 的内部路线再跨层撤销全部请求，而是发出 `cancelSearch(token)`，由真正持有该任务的一层决定取消范围。重点是**知道多少陌生对象的内部结构**，不是点号数量；同一个 Builder 的流式调用并不自动违反 LoD。见 [Dispatcher](lessons/15-real-call.md)。

## 模式辨析

| 现象 | 可以怎样描述 | 不应由此推出 |
|---|---|---|
| [FutureTask](lessons/03-executor.md) 保存待执行工作 | Command 加结果承诺 | 提交者一定能收到异常日志 |
| [Binder](lessons/10-binder.md) 保持服务调用外形 | Proxy 隐藏传输 | 本地和远端的耗时与失败语义相同 |
| [Interceptor](lessons/16-interceptors.md) 决定是否向后推进 | 责任链；前后包裹也有 Decorator 特征 | 所有层都可以短路或重复执行 |
| [Lifecycle](lessons/19-lifecycle.md) 维护观察者和状态 | 带追赶行为的 Observer | 所有通知都是历史事件队列 |
| [ViewModelProvider](lessons/20-view-model.md) 按需构造 | Factory 与对象存储配合 | 每次查询都执行 Factory |
| [Compose 状态策略](lessons/29-compose-state.md) 判断等价 | Strategy 让比较方式可替换 | 改策略就能监听任意普通字段 |

**阅读时最后问一句**：如果删除这个间接层，哪个真实用例先坏？若完全说不出来，先用代码与反例补证据，不要为了贴模式标签发明理由。
