# 21 · LiveData：连续 postValue 为什么少通知一次

← [20 ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](20-view-model.md) · [内容目录](../CONTENTS.md) · [22 Fragment 与 Activity Result：页面还在，View 怎么没了](22-fragment.md) →

> **本课目标**：手推待发槽、版本号、活跃门槛和重入。在仓库根目录运行 `python3 tools/study.py show 21` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

后台连续 `postValue(A)`、`postValue(B)`，UI 只看到 B；换成两次 `setValue(B)` 却看到两次。LiveData 有两个不同关口：主线程前的一格待发槽、主线程内按观察者比较的版本号。

> **源码范围**：LiveData 2.8.7。JVM 实验手动推进队列，区分待发槽与回调重入。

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

例：主线程同一调用栈先 post A 后立即 set B。B 同步走版本分发，等主线程返回队列再取 A，最后状态反而是 A。接下来去掉异步投递这个变量，只看同步回调里的重入。

### O1 的回调又写了一次，为什么 O2 没见到第一版？

这一次完全不调用 postValue。两个观察者均活跃，按 O1、O2 注册；LiveData 起始无值，版本和两个游标都是 -1。只让 O1 在收到 A 时写一次 B，不在收到 B 时再写。

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:137-144`

```java
// 导读：内层分发看见外层正在运行，只设置“本轮观察过时”并返回。新值与版本在调用这里以前就已经写入。
void dispatchingValue(@Nullable ObserverWrapper initiator) {
    if (mDispatchingValue) {
        mDispatchInvalidated = true;
        return;
    }
    mDispatchingValue = true;
    do {
        mDispatchInvalidated = false;
```

**源码 · lifecycle-livedata-core:2.8.7**　`ld!androidx/lifecycle/LiveData.java:149-158`

```java
// 导读：每调用一个观察者都检查是否需要重来。不是把所有旧版本排队，更不是恢复到原来的迭代位置。
        for (Iterator<Map.Entry<Observer<? super T>, ObserverWrapper>> iterator =
                mObservers.iteratorWithAdditions(); iterator.hasNext(); ) {
            considerNotify(iterator.next().getValue());
            if (mDispatchInvalidated) {
                break;
            }
        }
    }
} while (mDispatchInvalidated);
mDispatchingValue = false;
```

| 动作 | mData / mVersion | O1 游标 | O2 游标 | 下一步 |
|---|---|---:|---:|---|
| 外层 set A | A / 0 | -1 | -1 | 开始扫描 |
| 进入 O1(A) | A / 0 | 0 | -1 | 用户代码写 B |
| 内层 set B | B / 1 | 0 | -1 | 置失效，内层返回 |
| 外层重扫 O1 | B / 1 | 1 | -1 | O1(B) 不再写入 |
| 继续 O2 | B / 1 | 1 | 1 | O2 只收到 B |

把注册顺序反过来，O2 在 O1 改值前已收到 A，重扫还会看到 B。同一组 `setValue` 就得出了两种通知轨迹。若 O1 每次都写回原值，版本照样增加，可能不断重扫；“避免递归进入”不等于“自动停止反馈循环”。用单向状态更新或先比较业务值来断开反馈。

```mermaid
sequenceDiagram
    participant L as LiveData
    participant A as O1
    participant B as O2
    L->>A: 通知 A，先记版本 0
    A->>L: setValue B，版本变 1
    L-->>A: 标记失效，内层返回
    A-->>L: 外层恢复后中断旧遍历
    L->>A: 重扫，通知 B
    L->>B: 首次通知即为 B
```

**实测**：`python3 labs/run.py lifecycle` 使用真实的 AndroidX 2.8.7 分发实现。O1 先注册时日志是 `O1:A → O1:B → O2:B`；O2 先注册时为 `O2:A → O1:A → O2:B → O1:B`。另一次先 post A、post B、set C，最后才手动放行唯一的排队动作，得到 `C → B`。这三次对照把重入、注册顺序、待发槽分开了。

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
