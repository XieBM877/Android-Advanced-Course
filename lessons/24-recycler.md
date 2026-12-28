# 24 · RecyclerView：复用的到底是什么

← [23 Navigation：同一目的地为何有两个 ViewModel](23-navigation.md) · [内容目录](../CONTENTS.md) · [51 App Startup、AppCompat 与 Core KTX：启动隐形成本](51-startup.md) →

> **本课目标**：区分缓存命中、重新绑定和异步 diff 过期。在仓库根目录运行 `python3 tools/study.py show 24` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

快速滚动出现错图，提交新 List 又偶尔不刷新。前者常是 **holder 身份与行身份混淆**，后者常是 **前后快照其实指向同一对象**。两条路径最后在 bind 相遇。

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

**源码 · recyclerview:1.3.0**　`rv!androidx/recyclerview/widget/RecyclerView.java:6847-6849`

```java
// 导读：在需要绑定的分支，把布局位置映射到 Adapter 数据位置。预取预算也是条件之一。
    final int offsetPosition = mAdapterHelper.findPositionOffset(position);
    bound = tryBindViewHolderByDeadline(holder, offsetPosition, position, deadlineNs);
}
```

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
