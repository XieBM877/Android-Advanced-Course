# 从一次点击读懂 Android 源码

假设你维护一个搜索页：输入 A 后立刻改搜 B，旋转屏幕，B 先到，A 最后到。为什么界面会显示旧数据？为什么返回页面又发了一次请求？这套课的终点是能沿着线程、请求、数据库和页面生命周期，找到**第一处允许错误发生的代码**。

**直接开始**：[第 01 课 · 为什么同一个 key 也找不到](lessons/01-hash-map.md) → [独立练习](exercises/01-hash-map.md) → [完成后对照解析](answers/01-hash-map.md)。想先看 Android 的代表课，可以从 [第 08 课 · Handler.post](lessons/08-handler.md) 切入。

## 八周路线

共 32 份讲义、96 道练习，每课的题面和答案分别成文。完整的逐课链接、验收标准与后续专题见 [ROADMAP.md](ROADMAP.md)。每周四课是建议节奏，不是强制进度。

| 周 | 入口 | 这周用白纸回答的问题 |
|---|---|---|
| 1 | [01–04 · Java 与 Kotlin 基础](lessons/01-hash-map.md) | key、线程和延迟属性各把值放在哪？ |
| 2 | [05–08 · 协程与消息](lessons/05-continuation.md) | 挂起、取消、切线程、进队列有什么区别？ |
| 3 | [09–12 · Framework](lessons/09-message-queue.md) | 从进程绑定到 Activity，谁安排了下一帧？ |
| 4 | [13–16 · UI 到网络](lessons/13-touch.md) | 一次触摸如何被取消，一次请求如何被拦截？ |
| 5 | [17–20 · 缓存与生命周期](lessons/17-retry-cache.md) | 哪些资源可以复用，谁负责最后释放？ |
| 6 | [21–24 · 页面与列表](lessons/21-live-data.md) | 观察者、View、返回栈和列表项的身份相同吗？ |
| 7 | [25–28 · 数据与后台任务](lessons/25-room.md) | 谁保证写入顺序，重试为什么仍要考虑幂等？ |
| 8 | [29–32 · Compose、Hilt 与综合排障](lessons/29-compose-state.md) | 怎样证明旧响应不会再覆盖新内容？ |

## 每课怎样读

1. **先猜**。只读开头，把预期顺序写下来。比如 `post` 是否直接调用 `run`？是在入队前还是在分发时决定执行线程？
2. **再追**。沿箭头给调用链标线程和 owner。每块“源码”先看中文导读，再看原文中的 `if`、赋值和提前返回。遇到省略处回原文件读上下文。
3. **改一个条件**。把“同一个对象”换成“相等的新对象”，把“同一进程”换成“跨进程”，或故意让旧请求最后完成。只记能被证据支持的结论。
4. **闭卷讲给别人听**。从讲义末尾进入 `exercises/`，做完再点到 `answers/`。答错时在自己的笔记里留下“误判 → 关键行 → 新反例”，不要只抄答案。

## 证据与工具

- [源码定位与版本](SOURCES.md)：固定版本，122 段连续短摘录，来自 61 个源文件。SDK 35 中的 Java/Framework、Kotlin stdlib 2.1.10、协程 1.10.2、OkHttp 4.10.0 和各自注明版本的 AndroidX，不是依赖升级建议。
- [六项设计原则与模式](DESIGN.md)：用一个搜索页演示如何评审，区分源码事实与改造建议。
- [离线 JVM 实验](labs/README.md)：不搭 Android 工程也能验证 Java、Kotlin、协程以及 OkHttp 的部分行为。设备断点和系统时序是独立练习。
- [第 32 课 · 综合实战](lessons/32-feed.md)：把慢请求、进程与页面边界、响应关闭、数据库提交串起来。它是设计演练，不是已发布的 Android 应用。
- [优化后的主提示词](agent.md) 与 [仓库入口约定](AGENTS.md)：后续可直接要求“按主提示词继续补读某个专题”，保留相同的出处、练习与验证规则。

```bash
python3 tools/study.py check         # 纯文档检查，无需 Android SDK
python3 tools/study.py show 08 -C 8  # 读 Handler 原文件上下文，需要对应 SDK sources
python3 tools/study.py verify        # 所有摘录与本地源码逐段核对
python3 labs/run.py                  # 在临时目录编译并运行 JVM 实验
```

**范围**：这是一套源码精读笔记，不需要构建整个 AOSP。Jetpack 首轮聚焦常用架构、数据、后台工作、传统 UI 与 Compose；专项设备库、完整系统服务端和 native 链路另列在路线末尾，不算已精读内容。
