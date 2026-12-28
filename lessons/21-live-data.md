# 21 · LiveData：连续 postValue 为什么少通知一次

← [20 ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](20-view-model.md) · [内容目录](../CONTENTS.md) · [22 Fragment 与 Activity Result：页面还在，View 怎么没了](22-fragment.md) →

> **本课目标**：手推待发槽、版本号、活跃门槛和重入。在仓库根目录运行 `python3 tools/study.py show 21` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

后台连续 `postValue(A)`、`postValue(B)`，UI 只看到 B；换成两次 `setValue(B)` 却看到两次。LiveData 有两个不同关口：主线程前的一格待发槽、主线程内按观察者比较的版本号。

## 先走调用链

```text
任意发送线程：postValue → 锁内更新 mPendingData → 首次安排 mPostValueRunnable
主线程：Runnable 取槽并重置 → setValue → mVersion++ → dispatchingValue → considerNotify → onChanged
生命周期：活跃状态变化 → 对该 observer 重新检查最新版本
```

```mermaid
sequenceDiagram
    participant A as 后台线程
    participant B as 待发槽
    participant C as 主线程
    participant D as LiveData
    participant E as 活跃观察者
    A->>B: 写 A 并投递一次
    A->>B: 主线程取走前用 B 覆盖
    C->>B: 取 B 后清空
    C->>D: setValue 并增加版本
    D->>E: 按版本通知
```

## 对着源码推演

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:284-294`

```java
// 导读：postTask 取决于写入前是否为空。只有第一位写入者安排 Runnable，后续仍覆盖槽。
protected void postValue(T value) {
    boolean postTask;
    synchronized (mDataLock) {
        postTask = mPendingData == NOT_SET;
        mPendingData = value;
    }
    if (!postTask) {
        return;
    }
    ArchTaskExecutor.getInstance().postToMainThread(mPostValueRunnable);
}
```

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:87-94`

```java
// 导读：在锁内取出并清空，锁外进入 setValue。重置后到达的值可安排下一轮。
public void run() {
    Object newValue;
    synchronized (mDataLock) {
        newValue = mPendingData;
        mPendingData = NOT_SET;
    }
    setValue((T) newValue);
}
```

把时序画成 `未设置 → A（排一次）→ B（覆盖）→ 主线程取 B → 未设置`。丢 A 的前提是主线程没有在两次写之间取走 A；若已取走，两个值都可能交付。哨兵不是 null，所以 null 也能作为数据。`getValue()` 读的是已提交状态，不保证看见还在槽中的值。

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:305-310`

```java
// 导读：Java 的 setValue 与 Kotlin 的 mutable.value = x 都走这一主线程路径，不做 equals 去重。
protected void setValue(T value) {
    assertMainThread("setValue");
    mVersion++;
    mData = value;
    dispatchingValue(null);
}
```

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:129-133`

```java
// 导读：通过活跃性检查之后，只有观察者尚未收到当前版本才回调。调用用户代码以前先记账。
if (observer.mLastVersion >= mVersion) {
    return;
}
observer.mLastVersion = mVersion;
observer.mObserver.onChanged((T) mData);
```

例：主线程同一调用栈先 post A 后立即 set B。B 同步走版本分发，等主线程返回队列再取 A，最后状态反而是 A。再考虑重入：O1 收到版本 1 后立刻 set 版本 2，`dispatchingValue` 的 138–157 行将本轮标记失效并重扫。若 O2 尚未处理 1，它可能只看到 2。LiveData 不是逐事件可靠广播。

## 设计模式与取舍

带生命周期门控的 Observer 加合并投递，版本比较解决“谁见过这一版”，不是比较值本身。便利之处是自动追最新状态，代价是中间态可能丢失。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 区分待发槽、已提交数据和每个观察者游标。 |
| OCP | 通过转换或中介增加派生展示。 |
| LSP | 换成 StateFlow 必须评估相等判断与初值。 |
| ISP | 对外暴露 LiveData 而非 MutableLiveData。 |
| DIP | UI 依赖可观察状态，不依赖生产线程。 |
| LoD | 不从多个页面共同改写同一个公开可变槽。 |

## 易混点与验证

- **活跃与注册**：带 owner 的观察者低于 STARTED 通常不接收，恢复时看版本；observeForever 要主动移除。
- **同步写与异步投递**：主线程调用 postValue 仍走投递，不能当 setValue 的无条件同义词。
- **验证**：在真实主线程一次回调中先 post A 再 set B，记录 O1、O2 和 Runnable 次序；会把任务立即执行的测试 executor 可能改变现象。

[闭卷练习 21](../exercises/21-live-data.md) · ← [20 ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](20-view-model.md) · [内容目录](../CONTENTS.md) · [22 Fragment 与 Activity Result：页面还在，View 怎么没了](22-fragment.md) →
