# 24 · RecyclerView：复用的到底是什么

← [23 Navigation：同一目的地为何有两个 ViewModel](23-navigation.md) · [内容目录](../CONTENTS.md) · [51 App Startup、AppCompat 与 Core KTX：启动隐形成本](51-startup.md) →

> **本课目标**：区分缓存命中、重新绑定和异步 diff 过期。在仓库根目录运行 `python3 tools/study.py show 24` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

快速滚动出现错图，提交新 List 又偶尔不刷新。前者常是 **holder 身份与行身份混淆**，后者常是 **前后快照其实指向同一对象**。两条路径最后在 bind 相遇。

> **源码范围**：RecyclerView 1.3.0。

## 先走调用链

```text
UI 布局：LayoutManager → Recycler.getViewForPosition → tryGetViewHolderForPositionByDeadline → 候选查找 → 必要时创建和 bind
新旧非空不同列表：ListAdapter.submitList → AsyncListDiffer.submitList ⇢ 后台 DiffUtil ⇢ 主执行器校验 generation → latchList → 更新通知
```

```mermaid
sequenceDiagram
    participant A as 布局管理器
    participant B as 回收器
    participant C as 池
    participant D as 适配器
    participant E as 后台计算
    participant F as 主线程
    A->>B: 请求某个位置
    B->>C: 缓存失配后按类型查找
    B->>D: 需要时重新绑定
    E-->>F: diff 计算完成
    F->>D: 只提交仍为当前代的结果
```

## 对着源码推演

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/RecyclerView.java:6789-6795`

```java
// 导读：从共享池按 viewType 取结构相容的 holder，再重置内部记录。不是按业务 ID 取旧内容。
holder = getRecycledViewPool().getRecycledView(type);
if (holder != null) {
    holder.resetInternal();
    if (FORCE_INVALIDATE_DISPLAY_LIST) {
        invalidateDisplayListInt(holder);
    }
}
```

先前还可能检查 pre-layout 的 changed scrap、按位置查 scrap/隐藏/缓存、stable ID 以及自定义扩展。它们有前提和校验，不是每次依次穿过固定四层。命中仍有效且已绑定的缓存有机会跳过 bind；池命中只省创建，通常还要装入新行的数据。

教学场景：holder H 先绑定 A 再绑定 B。A 的图片晚于 B 返回，若只持有 H 就会覆盖 B。绑定时重置占位、选中态、可见性，取消旧加载并校验当前绑定 ID。点击时重新取 `bindingAdapterPosition` 并检查 NO_POSITION，或传不可变业务 ID，不要长期捕获第一次的 position。

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/AsyncListDiffer.java:254-262`

```java
// 导读：先递增 generation，随后若是同一列表引用便快速返回，连 diff 都不一定发生。
final int runGeneration = ++mMaxScheduledGeneration;

if (newList == mList) {
    // nothing to do (Note - still had to inc generation, since may have ongoing work)
    if (commitCallback != null) {
        commitCallback.run();
    }
    return;
}
```

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/AsyncListDiffer.java:348-353`

```java
// 导读：较慢的旧计算返回时先比较代数。过时代的结果不会覆盖新列表。
@Override
public void run() {
    if (mMaxScheduledGeneration == runGeneration) {
        latchList(newList, result, commitCallback);
    }
}
```

先提交版本 10 再提交 11，若 11 先完成，10 即使算完也不提交。`areItemsTheSame` 判断是不是同一行，`areContentsTheSame` 判断显示内容需不需要变化。Kotlin `toList()` 只是浅拷贝；Java `new ArrayList<>(old)` 同理，共享可变行仍可能破坏比较。

### 拿到 holder 后，什么条件决定是否重新绑定？

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/RecyclerView.java:6719-6727`

```java
// 导读：预布局先试 changed scrap；普通候选也要过位置与类型等有效性检查。找到非空对象并不是整个复用过程结束。
if (mState.isPreLayout()) {
    holder = getChangedScrapViewForPosition(position);
    fromScrapOrHiddenOrCache = holder != null;
}
// 1) Find by position from scrap/hidden list/cache
if (holder == null) {
    holder = getScrapOrHiddenOrCachedHolderForPosition(position, dryRun);
    if (holder != null) {
        if (!validateViewHolderForOffsetPosition(holder)) {
```

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/RecyclerView.java:6837-6848`

```java
// 导读：真正决定 bind 的是这个条件。预布局且已绑定时先记位置；其他情况还要看未绑定、需要更新、已失效这三个标志。
boolean bound = false;
if (mState.isPreLayout() && holder.isBound()) {
    // do not update unless we absolutely have to.
    holder.mPreLayoutPosition = position;
} else if (!holder.isBound() || holder.needsUpdate() || holder.isInvalid()) {
    if (DEBUG && holder.isRemoved()) {
        throw new IllegalStateException("Removed holder should be bound and it should"
                + " come here only in pre-layout. Holder: " + holder
                + exceptionLabel());
    }
    final int offsetPosition = mAdapterHelper.findPositionOffset(position);
    bound = tryBindViewHolderByDeadline(holder, offsetPosition, position, deadlineNs);
```

把回收路径改成可观测的三种输入，均先假设没有被其他检查淘汰：

| 条件 | 此处发生什么 | 不应推断 |
|---|---|---|
| 非预布局，命中已绑定、未失效、无需更新的候选 | 跳过这次 bind | 不能认为 holder 每次滚回来都重新请求图片 |
| 从池拿到并 reset 的 holder | 需要尝试绑定，受 deadline 等约束 | 免创建不等于免绑定 |
| pre-layout 且已有绑定 | 记 preLayoutPosition，保留旧信息 | 不能拿这个位置作为最终业务 ID |

要分辨卡顿来自 inflate 还是 bind，逐 `viewType` 计 `onCreateViewHolder`、全量 bind、payload bind、图片完成与 item ID。池命中已经很高却仍慢时，继续扩大池只增加滞留的 View。先验证真正的长尾是否是重复格式化、同步解码或错误的 diff 输入。

## 设计模式与取舍

RecyclerView 结合 Adapter、对象池和可替换的 LayoutManager。AsyncListDiffer 用代数校验解决旧结果覆盖，不意味着旧任务没花 CPU。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | bind 只反映当前行，加载层处理请求生命周期。 |
| OCP | 新增布局策略不改回收机制。 |
| LSP | 同一 viewType 的 holder 必须真的结构兼容。 |
| ISP | 差异比较只需要身份和显示内容判断。 |
| DIP | 向 binder 注入图片加载器，测试可乱序回调。 |
| LoD | 行点击传 ID，不穿透父层列表内部结构。 |

## 易混点与验证

- **stable ID 与 viewType**：前者描述项目身份，后者区分可复用结构；后者相同不代表数据一样。
- **commitCallback 与必达通知**：过时代的 diff 可能被丢弃，不能拿每次回调当业务确认。
- **验证（设备）**：打印 holder 身份、绑定 ID、图片请求 ID 与完成顺序。固定让 A 晚于 B 返回，再用“同引用提交”和“新不可变快照”对照。

[闭卷练习 24](../exercises/24-recycler.md) · ← [23 Navigation：同一目的地为何有两个 ViewModel](23-navigation.md) · [内容目录](../CONTENTS.md) · [51 App Startup、AppCompat 与 Core KTX：启动隐形成本](51-startup.md) →
