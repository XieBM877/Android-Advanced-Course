# 03 · ThreadPoolExecutor：排队、拒绝与消失的异常

← [02 ThreadLocal：同一个 key，为什么读到别人的请求](02-thread-local.md) · [内容目录](../CONTENTS.md) · [35 JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](35-jmm-aqs.md) →

> **本课目标**：用四个任务走完准入策略，读懂 FutureTask 终态。在仓库根目录运行 `python3 tools/study.py show 03` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

线程池最大线程数写了 8，为什么多数时候只有 2 条在跑？异常为什么没进默认异常处理器？要分开看两关：池决定接不接任务，任务包装器决定结果往哪走。

## 先走调用链

```text
提交线程：submit(Callable) → newTaskFor → execute(FutureTask) → 建 worker、入队或拒绝
worker：runWorker → FutureTask.run → Callable.call → set 或 setException
等待线程：Future.get → 等待终态 → report → 返回值或抛异常
```

```mermaid
sequenceDiagram
    participant A as 提交方
    participant B as 线程池
    participant C as 工作线程
    participant D as 队列
    participant E as Future
    A->>B: submit 包装 FutureTask
    B->>C: 优先补核心线程
    B->>D: 核心已满尝试 offer
    B->>C: 队列满再尝试扩充
    C->>E: 记录结果或异常
    A->>E: get 观察终态
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ThreadPoolExecutor.java:1360-1374`

```java
// 导读：先尝试补核心 worker，再尝试入队；只有入队路径走不通才尝试非核心名额。
int c = ctl.get();
if (workerCountOf(c) < corePoolSize) {
    if (addWorker(command, true))
        return;
    c = ctl.get();
}
if (isRunning(c) && workQueue.offer(command)) {
    int recheck = ctl.get();
    if (! isRunning(recheck) && remove(command))
        reject(command);
    else if (workerCountOf(recheck) == 0)
        addWorker(null, false);
}
else if (!addWorker(command, false))
    reject(command);
```

`ctl` 把运行状态与 worker 数带在同一份快照里；worker 数不是正在忙的数量。核心线程创建失败要重读快照。`offer` 不会等队列腾位。成功入队后第 1367 行再次读取，因为另一个线程可能刚 shutdown。能从队列撤回才拒绝，否则可能已经开始。零 worker 时用空首任务启动消费者，避免队列孤悬。

**按时间手推**：core=1、max=2、容量=1、默认 AbortPolicy，所有已开始任务都在等同一道闸门。A 占核心，B 入队，C 因队满成了新 worker 的首任务，D 被拒绝。C 可以早于 B 开始，FIFO 只约束那条队列。无界队列通常让最大数发挥不了作用，积压成本转成等待时间和内存。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/AbstractExecutorService.java:142-147`

```java
// 导读：submit 不是另一套调度器，送入 execute 的对象变了。
public <T> Future<T> submit(Callable<T> task) {
    if (task == null) throw new NullPointerException();
    RunnableFuture<T> ftask = newTaskFor(task);
    execute(ftask);
    return ftask;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/FutureTask.java:263-272`

```java
// 导读：捕获业务异常并记录到 Future。ran 防止失败结果又被当成正常 null。
try {
    result = c.call();
    ran = true;
} catch (Throwable ex) {
    result = null;
    ran = false;
    setException(ex);
}
if (ran)
    set(result);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/FutureTask.java:116-123`

```java
// 导读：结果、取消、失败三种出口；异常原因在 ExecutionException.cause。
private V report(int s) throws ExecutionException {
    Object x = outcome;
    if (s == NORMAL)
        return (V)x;
    if (s >= CANCELLED)
        throw new CancellationException();
    throw new ExecutionException((Throwable)x);
}
```

直接 `execute` 一个会抛出未捕获 RuntimeException 的普通 Runnable，与 `execute` 一个 FutureTask 不同。看的是任务有没有吞下异常，而非方法名字。`submit` 在提交阶段也可能同步抛拒绝异常，连 Future 都拿不到。Kotlin 的 `runCatching { pool.submit(...) }` 只圈住提交，不会捕获未来的执行失败。

## 设计模式与取舍

Executor 抽象分离提交与执行；Runnable 像 Command，RejectedExecutionHandler 是 Strategy，FutureTask 把执行入口与结果承诺放在一起。定制策略会改变调用方延迟，不能只看吞吐。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 准入、执行、结果观察是三份责任。 |
| OCP | 通过队列和拒绝策略替换过载行为。 |
| LSP | 需要最终完成的 Future 时，静默丢弃策略破坏业务预期。 |
| ISP | 只提交任务的调用方可只拿 Executor。 |
| DIP | 业务接收执行抽象，测试可注入可控执行器。 |
| LoD | 不要让页面通过窥探池内部队列判断业务完成。 |

## 易混点与验证

- **volatile 与原子性**：可见的计数变量做 `++` 仍是读改写；并发准入不能靠一次普通读。CAS 也不代表整个任务无锁。
- **取消与终止**：`cancel(true)` 可以尝试中断，不保证业务立即停止；主线程 `get()` 仍会阻塞 UI。
- **验证**：JVM 实验用 latch 固定四次提交的前提。把容量改为 3，观察 D 不再被拒绝，别在释放闸门前等待所有 Future。

[闭卷练习 03](../exercises/03-executor.md) · ← [02 ThreadLocal：同一个 key，为什么读到别人的请求](02-thread-local.md) · [内容目录](../CONTENTS.md) · [35 JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](35-jmm-aqs.md) →
