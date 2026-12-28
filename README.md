# 从一次点击读懂 Android 源码

假设你维护一个搜索页：输入 A 后立刻改搜 B，旋转屏幕，B 先到，A 最后到。为什么界面会显示旧数据？为什么返回页面又发了一次请求？这套课的终点是能沿着线程、请求、数据库和页面生命周期，找到**第一处允许错误发生的代码**。

**[打开完整内容目录](CONTENTS.md)** · [学习计划与阶段验收](ROADMAP.md) · [源码地图](SOURCES.md) · [离线实验](labs/README.md)

共 **64 课、263 道独立练习、432 段可核对源码**。每课有 Mermaid 时序图、文字调用链、源码导读、设计模式和六项原则、易错点与验证方法；题面和答案分别保存在 `exercises/`、`answers/`。先做题再从题面进入答案。

**温习时怎么查漏**：第 01 课有 11 道分支推演；第 02–64 课的第 4 题都针对一个容易被简化错的条件。先闭卷做这道题，再回讲义的「设计模式与取舍」之前读对应反例。答题时说清版本、初始状态、关键判断，以及只改一个条件后结果是否改变。

## 从哪里开始

课号是固定引用，不是阅读步数。第一轮 01–32 的链接全部保留，新增 33–64 按依赖插入。照目录或讲义的左右导航前进即可。建议每周四课，十六周走完，重点难题可多用一周做反例和复盘。

| 你想解决的事 | 直接走这条线 |
|---|---|
| 从头学并发容器 | [01 HashMap](lessons/01-hash-map.md) → [33 CHM 读写](lessons/33-chm.md) → [34 协作扩容](lessons/34-chm-transfer.md) → [35 JMM 与 AQS](lessons/35-jmm-aqs.md) |
| 理解挂起与线程 | [05 Continuation](lessons/05-continuation.md) → [36 JVM 字节码](lessons/36-jvm-abi.md) → [37 Channel](lessons/37-channel.md) → [38 调度与重入](lessons/38-dispatcher.md) |
| 追一次主线程等待 | [08 Handler](lessons/08-handler.md) → [09 旧队列](lessons/09-message-queue.md) → [39 Linux](lessons/39-native-poll.md) → [40 DeliQueue](lessons/40-deliqueue.md) → [41 防丢唤醒](lessons/41-wake-race.md) |
| 排查冷启动和 ANR | [42 Zygote 与 AMS](lessons/42-zygote.md) → [43 ATMS 与 WMS](lessons/43-atms.md) → [44 Binder 驱动](lessons/44-binder-driver.md) → [45 输入与呈现](lessons/45-input-anr.md) |
| 追一个网络接口 | [15 OkHttp](lessons/15-real-call.md) → [46 动态代理](lessons/46-retrofit.md) → [47 两类工厂](lessons/47-retrofit-call.md) → [48 suspend](lessons/48-retrofit-suspend.md) → [50 连接竞速](lessons/50-okhttp5.md) |
| 做架构与性能评审 | [32 乱序响应](lessons/32-feed.md) → [57 分页一致性](lessons/57-mediator.md) → [59 性能验收](lessons/59-benchmark.md) → [64 资深实战](lessons/64-senior.md) |

## 每课怎样读

1. **先猜**。只读开头，把预期顺序写下来。比如 `post` 是否直接调用 `run`？是在入队前还是在分发时决定执行线程？
2. **再追**。沿箭头给调用链标线程和 owner。每块“源码”先看中文导读，再看原文中的 `if`、赋值和提前返回。遇到省略处回原文件读上下文。
3. **改一个条件**。把“同一个对象”换成“相等的新对象”，把“同一进程”换成“跨进程”，或故意让旧请求最后完成。只记能被证据支持的结论。
4. **闭卷讲给别人听**。从讲义末尾进入 `exercises/`，做完再点到 `answers/`。答错时在自己的笔记里留下“误判 → 关键行 → 新反例”，不要只抄答案。

## 证据与工具

- [源码定位与版本](SOURCES.md)：固定版本，432 段连续短摘录，来自 141 个源文件。第 01 课对读 OpenJDK 7u80、8u402 与 Android SDK 35。其余样本包括 SDK 35 中的 Java/Framework、Kotlin stdlib 2.1.10、协程 1.10.2、AOSP Android 17 QPR2、Android Common Kernel 6.18、OkHttp 4.10.0/5.3.2、Retrofit 3.0.0 和各自注明版本的 AndroidX，不是依赖升级建议。
- [六项设计原则与模式](DESIGN.md)：用一个搜索页演示如何评审，区分源码事实与改造建议。
- [离线实验](labs/README.md)：不用搭 Android 工程也能验证 Java、Kotlin、Lifecycle、LiveData、Retrofit、OkHttp 和 Okio 的部分行为，以及队列交错模型和 SQLite 回滚。设备断点和系统时序是独立练习。
- [第 32 课 · 综合实战](lessons/32-feed.md)：把慢请求、进程与页面边界、响应关闭、数据库提交串起来。它是设计演练，不是已发布的 Android 应用。
- [优化后的主提示词](agent.md) 与 [仓库入口约定](AGENTS.md)：后续可直接要求“按主提示词继续补读某个专题”，保留相同的出处、练习与验证规则。

```bash
python3 tools/study.py check         # 纯文档检查，无需 Android SDK
python3 tools/study.py show 08 -C 8  # 读 Handler 原文件上下文，需要对应 SDK sources
python3 tools/study.py verify        # 所有摘录与本地源码逐段核对
python3 labs/run.py                  # 在临时目录编译并运行 JVM 实验
python3 labs/queue_model.py          # 手推两种等待协议的交错
python3 labs/feed_store.py           # 对临时 SQLite 库注入过期结果和中途失败
```

**范围**：这是源码课程，不是 Android 应用。第 39–45 课下钻系统与 Linux 代表路径；第 51–63 课扩展 Jetpack、性能、相机、媒体与多设备 UI。时序图是阅读示意而非实测 trace。设备行为须在对应构建验证，尤其不能把任一分支里存在的实现当作所有 ROM 的默认值。
