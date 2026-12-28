# 53 · View Binding 与 Data Binding：生成代码与重新绑定

← [52 SavedStateRegistry、Activity Result 与 Lifecycle 测试](52-savedstate.md) · [内容目录](../CONTENTS.md) · [25 Room：一次写入怎样让查询 Flow 更新](25-room.md) →

> **本课目标**：区分查找 View、表达式失效及回调合并。在仓库根目录运行 `python3 tools/study.py show 53` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

布局都生成了 `FooBinding`，为什么一个需要手写 setText，另一个能跟着数据刷新？相似的生成类名背后分别是**引用查找**与**失效后计算表达式**。

## 先走调用链

```text
View Binding：生成的 inflate 或 bind → 按 id 找子树 → 缓存类型化引用
Data Binding：字段变化 → 标记表达式失效 → requestRebind → 生命周期和去重门控
帧或 Handler 回调 → executePendingBindings → 生成类 executeBindings
```

```mermaid
sequenceDiagram
    participant A as 生成类
    participant B as View树
    participant C as 业务
    participant D as 可观察字段
    participant E as DataBinding
    participant F as 生命周期
    participant G as 帧回调
    A->>B: 查找所需子节点
    C->>D: 写入新数据
    D->>E: 请求重新绑定
    E->>F: 检查能否执行
    E->>G: 合并预约
    G->>A: 执行失效表达式
```

## 对着源码推演

**源码 · viewbinding:8.7.3**　`vb!androidx/viewbinding/ViewBindings.java:39-51`

```java
// 导读：这个 helper 从 root 的子树开始查找。它没有注册数据监听，也不是每次访问字段都重新遍历。
public static <T extends View> T findChildViewById(View rootView, @IdRes int id) {
    if (!(rootView instanceof ViewGroup)) {
        return null;
    }
    final ViewGroup rootViewGroup = (ViewGroup) rootView;
    final int childCount = rootViewGroup.getChildCount();
    for (int i = 0; i < childCount; i++) {
        final T view = rootViewGroup.getChildAt(i).findViewById(id);
        if (view != null) {
            return view;
        }
    }
    return null;
```

生成类会按具体布局处理根节点与必需 ID。把另一个布局的 root 错传给 bind，即使 Java 类型允许，仍可能在运行时因缺少子控件失败。实际项目到构建目录搜索 `FooBinding` 与 `FooBindingImpl`，不要把这里的库 helper 当成本项目生成文件。

**源码 · databinding-runtime:8.7.3**　`db!androidx/databinding/ViewDataBinding.java:609-619`

```java
// 导读：包含布局可把请求上交外层；若存在生命周期 owner 且低于 STARTED，本分支暂不排任务。
protected void requestRebind() {
    if (mContainingBinding != null) {
        mContainingBinding.requestRebind();
    } else {
        final LifecycleOwner owner = this.mLifecycleOwner;
        if (owner != null) {
            Lifecycle.State state = owner.getLifecycle().getCurrentState();
            if (!state.isAtLeast(Lifecycle.State.STARTED)) {
                return; // wait until lifecycle owner is started
            }
        }
```

**源码 · databinding-runtime:8.7.3**　`db!androidx/databinding/ViewDataBinding.java:620-630`

```java
// 导读：同一 pending 窗口内只安排一次执行。根据实现条件交给 Choreographer 或 Handler。
synchronized (this) {
    if (mPendingRebind) {
        return;
    }
    mPendingRebind = true;
}
if (USE_CHOREOGRAPHER) {
    mChoreographer.postFrameCallback(mFrameCallback);
} else {
    mUIThreadHandler.post(mRebindRunnable);
}
```

**源码 · databinding-runtime:8.7.3**　`db!androidx/databinding/ViewDataBinding.java:537-537`

```java
// 导读：最终表达式计算由生成子类实现。要继续追代码生成产物，不能在基类里寻找具体的 setText。
protected abstract void executeBindings();
```

假设同一帧内 title 连改三次。表达式可能只执行一次并读最新值，不保证把三个中间值都画出来。这里的 mPendingRebind 与第 21 课 LiveData 待发槽是两个独立合并点。Fragment 中赋 `binding.lifecycleOwner = viewLifecycleOwner` 让依赖生命周期的绑定跟随这一轮 View；销毁时仍应清理自身字段和外部监听。

## 设计模式与取舍

View Binding 接近类型安全的视图引用入口，Data Binding 结合 Observer 与生成的更新模板。减少胶水的代价是排障要跨运行库和生成代码。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 查找、观察和渲染分层。 |
| OCP | BindingAdapter 扩展属性行为。 |
| LSP | 替代布局必须满足约定的 ID 和类型。 |
| ISP | 展示模型不暴露整个数据库。 |
| DIP | 绑定依赖稳定展示值。 |
| LoD | 表达式不要跨多层对象触发 I/O。 |

## 易混点与验证

- **dirty 与 pending**：前者说明哪些值需重算，后者说明是否已经安排一次执行。
- **有 binding 与活跃观察**：持有引用不意味着已注册可用的 LifecycleOwner。
- **验证**：在生成类的字段变化入口、requestRebind 和 executeBindings 打断点，比较连续写和跨帧写，再切 STOP。

[闭卷练习 53](../exercises/53-binding.md) · ← [52 SavedStateRegistry、Activity Result 与 Lifecycle 测试](52-savedstate.md) · [内容目录](../CONTENTS.md) · [25 Room：一次写入怎样让查询 Flow 更新](25-room.md) →
