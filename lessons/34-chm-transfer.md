# 34 · ConcurrentHashMap 扩容与计算：迁移时读者去哪找

← [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) · [内容目录](../CONTENTS.md) · [02 ThreadLocal：同一个 key，为什么读到别人的请求](02-thread-local.md) →

> **本课目标**：追踪 sizeCtl、区间认领、转发、计数和占位节点。在仓库根目录运行 `python3 tools/study.py show 34` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

扩容最难的问题不是“数组变成两倍”，而是读者还拿着旧数组时，如何既不让它断路，又允许写者搬家？把旧桶想成分批交接的路口：新路准备好后才放路标。

> **源码范围**：Android SDK 35 rev 1。

## 先走调用链

```text
新插入 → addCount → sizeCtl 判阈值 → transfer 分领区间 → 构造低高桶 → 发布 ForwardingNode
get 见负 hash → ForwardingNode.find 跟 nextTable；写者见 MOVED → helpTransfer 或切换表重试
computeIfAbsent 空槽 → ReservationNode → 执行映射 → finally 发布节点或清空
```

```mermaid
sequenceDiagram
    participant A as 迁移者
    participant B as 旧表
    participant C as 新表
    participant D as 读者
    participant E as 写者
    A->>B: 认领一段下标
    A->>C: 先发布 i 与 i 加 n
    A->>B: 最后在 i 安装转发节点
    D->>B: 发现 MOVED
    D->>C: 按新掩码继续找
    E->>B: 可帮忙搬迁，不重复搬同一桶
    A->>C: 最后一个参与者复扫并切换主表
```

## 对着源码推演

### 1. 容量控制与计数不是同一个字段

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2330-2340`

```java
// 导读：baseCount 单点竞争失败可分散到 CounterCell；低冲突不必一开始就分配一排计数槽。
CounterCell[] cs; long b, s;
if ((cs = counterCells) != null ||
    !U.compareAndSetLong(this, BASECOUNT, b = baseCount, s = b + x)) {
    CounterCell c; long v; int m;
    boolean uncontended = true;
    if (cs == null || (m = cs.length - 1) < 0 ||
        (c = cs[ThreadLocalRandom.getProbe() & m]) == null ||
        !(uncontended =
          U.compareAndSetLong(c, CELLVALUE, v = c.value, v + x))) {
        fullAddCount(x, uncontended);
        return;
```

`sizeCtl` 在初始化前可表示预期初始容量，初始化期间 -1，正常阶段是下次扩容阈值；扩容期间负值还编码 resize stamp 和参与信息。不要把任意负数绝对值直接当线程数。`sumCount` 汇合多个计数时并没有冻结并发写入，因此 `size()<limit` 后 put 不是容量预留。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2348-2358`

```java
// 导读：通过旧容量相关的 stamp 与状态判断，成功增加参与计数的线程可协助迁移。
while (s >= (long)(sc = sizeCtl) && (tab = table) != null &&
       (n = tab.length) < MAXIMUM_CAPACITY) {
    int rs = resizeStamp(n) << RESIZE_STAMP_SHIFT;
    if (sc < 0) {
        if (sc == rs + MAX_RESIZERS || sc == rs + 1 ||
            (nt = nextTable) == null || transferIndex <= 0)
            break;
        if (U.compareAndSetInt(this, SIZECTL, sc, sc + 1))
            transfer(tab, nt);
    }
    else if (U.compareAndSetInt(this, SIZECTL, sc, rs + 2))
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2459-2466`

```java
// 导读：CAS 向下推进 transferIndex，认领的是区间，不让每个线程都从头扫描。
else if (U.compareAndSetInt
         (this, TRANSFERINDEX, nextIndex,
          nextBound = (nextIndex > stride ?
                       nextIndex - stride : 0))) {
    bound = nextBound;
    i = nextIndex - 1;
    advance = false;
}
```

以教学区间 `[0,64)`、stride=16 为例，最先成功认领 `[48,64)`，其余线程重新读游标再领 `[32,48)`。`transferIndex=0` 表示领完，不代表搬完，所以还需要参与者退出计数与最后复扫。

### 2. 为什么只检查一位？

```mermaid
flowchart TD
    old["旧表长度 16 · 桶 3：hash 为 3、19、35"] --> bit{"hash AND 16"}
    bit -->|等于 0| low["新表桶 3：3 和 35"]
    bit -->|等于 16| high["新表桶 19：19"]
    low --> ready["两个新桶都已发布"]
    high --> ready
    ready --> fwd["最后把旧槽替换成 ForwardingNode"]
    fwd --> read["读者按新掩码定位"]
    fwd --> write["写者可帮助迁移其他区间"]
```

图里只画成员归属，不保证迁移后桶内的遍历顺序。先遮住图的下半部分，自己算一遍 19 的目的地，再问：如果先发路标、再补数据，哪一类读者会误判？

旧长度 n=16，原掩码 15，新掩码 31。旧桶 3 的扰动 hash 3、19、35 分别与 16 按位与，得到 0、16、0。于是前后两个留在 3，中间的去 19。无需再次调用业务 key 的 hashCode。`lastRun` 先找尾部连续同侧的那段，可共享其节点；其余前缀重建，不直接把读者还在走的旧链剪断。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2509-2518`

```java
// 导读：两条新路径先发布，旧槽最后才放 fwd。对调顺序会暴露通向空目标的路标。
for (Node<K,V> p = f; p != lastRun; p = p.next) {
    int ph = p.hash; K pk = p.key; V pv = p.val;
    if ((ph & n) == 0)
        ln = new Node<K,V>(ph, pk, pv, ln);
    else
        hn = new Node<K,V>(ph, pk, pv, hn);
}
setTabAt(nextTab, i, ln);
setTabAt(nextTab, i + n, hn);
setTabAt(tab, i, fwd);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2252-2263`

```java
// 导读：若新表也在扩容，更新 tab 继续外层循环，不是递归到栈耗尽。
if ((eh = e.hash) == h &&
    ((ek = e.key) == k || (ek != null && k.equals(ek))))
    return e;
if (eh < 0) {
    if (e instanceof ForwardingNode) {
        tab = ((ForwardingNode<K,V>)e).nextTable;
        continue outer;
    }
    else
        return e.find(h, k);
}
if ((e = e.next) == null)
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2470-2480`

```java
// 导读：协作者退出时并非人人提交新表。最后一位设置 finishing 再扫一遍。
if (finishing) {
    nextTable = null;
    table = nextTab;
    sizeCtl = (n << 1) - (n >>> 1);
    return;
}
if (U.compareAndSetInt(this, SIZECTL, sc = sizeCtl, sc - 1)) {
    if ((sc - 2) != resizeStamp(n) << RESIZE_STAMP_SHIFT)
        return;
    finishing = advance = true;
    i = n; // recheck before commit
```

上面的新阈值 `(n << 1) - (n >>> 1)` 对 n=16 是 24，即新长度 32 的四分之三。空桶迁移也要 CAS 放标记，否则有写者会在已处理的旧空槽偷偷插入。

### 3. 原子计算为什么不适合直接做网络请求？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:1706-1721`

```java
// 导读：占位节点保护空桶初始化。映射函数抛错时 finally 仍撤销占位，不会留下永久的假值。
else if ((f = tabAt(tab, i = (n - 1) & h)) == null) {
    Node<K,V> r = new ReservationNode<K,V>();
    synchronized (r) {
        if (casTabAt(tab, i, null, r)) {
            binCount = 1;
            Node<K,V> node = null;
            try {
                if ((val = mappingFunction.apply(key)) != null)
                    node = new Node<K,V>(h, key, val);
            } finally {
                setTabAt(tab, i, node);
            }
        }
    }
    if (binCount != 0)
        break;
```

一个调用算出 null 没有建立映射，下次可以再次算；抛异常、显式删除、进程重启也都会改变“只执行一次”的前提。冲突 key 也可能等在同一个桶。递归修改同一张表还可能触发递归更新检测。不要在锁里等待需要同一桶才能完成的另一个任务。

**更好的单飞设计**：短临界区只发布一个 Promise；获胜者在表操作之外执行慢 I/O，其他请求等待同一 Promise。成功、异常和取消都定义清理，使用 `remove(key, mine)` 避免清掉替代者。若等待者之一取消，先决定是只取消这名等待者，还是无人等待才停共享工作。第 46 课会看到 Retrofit 把方法解析放到独立占位锁上，而不是把建模过程塞进 CHM 的桶操作。

### 同一个桶拆成 7 和 6：为什么转发标记最后才写？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2547-2554`

```java
// 导读：先为两侧各选表示，再发布两个新槽，最后标记旧槽。另一侧为空时，足够大的整组可以直接复用原 TreeBin。
ln = (lc <= UNTREEIFY_THRESHOLD) ? untreeify(lo) :
    (hc != 0) ? new TreeBin<K,V>(lo) : t;
hn = (hc <= UNTREEIFY_THRESHOLD) ? untreeify(hi) :
    (lc != 0) ? new TreeBin<K,V>(hi) : t;
setTabAt(nextTab, i, ln);
setTabAt(nextTab, i + n, hn);
setTabAt(tab, i, fwd);
advance = true;
```

用第 01 课同样的低位分布，但以 **CHM 内部**已经计算好的非负 hash 为前提。旧容量 64，旧下标 1，旧树里 13 项。`hash & 64` 为零的有 7 个，其余 6 个。低组落新槽 1，需建 TreeBin；高组落 65，转回普通链。若 13 个全部在低组，另一边为空，读取第 2548 行可见低组复用 t，不必为了扩容把整棵相同的树重新搭一遍。

直接删除又不同：

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:3000-3013`

```java
// 导读：先维护 prev/next；过小的结构返回 true 让调用者作相应转换。判断的是树形，不是精确遍历计数。
if (pred == null)
    first = next;
else
    pred.next = next;
if (next != null)
    next.prev = pred;
if (first == null) {
    root = null;
    return true;
}
if ((r = root) == null || r.right == null || // too small
    (rl = r.left) == null || rl.left == null)
    return true;
lockRoot();
```

和 HashMap 的共同点是区分拆分与删除，不同点是并发读者可能还持有原桶引用。拆分时先发目标再发路标，是让从旧数组来的读者有连续查找路径。若实验只在全部线程结束后检查 size，恰好会漏掉“迁移期间短暂查不到已有键”的错误。更强测试是先写一组永不删除的哨兵键，再让写者添加互不重叠的键、读者全程核对哨兵值。

## 设计模式与取舍

ForwardingNode 是过渡期的间接层，ReservationNode 表示正在计算而非缓存命中。协作迁移能分摊大暂停，但参与写者也会承担部分迁移成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 计数、迁移和慢业务计算分别建模。 |
| OCP | 更换加载策略不改变并发索引协议。 |
| LSP | Promise 替代直接值时必须显式定义异常与取消。 |
| ISP | 只读者不需要发起迁移的业务能力。 |
| DIP | 单飞组件依赖异步加载端口。 |
| LoD | 外部不能顺着 nextTable 判断缓存是否稳定。 |

## 易混点与验证

- **协助与跟随**：写路径可 helpTransfer，普通 get 的 find 只跟路标，不能说所有访问者都会搬桶。
- **每次原子与永久唯一**：computeIfAbsent 的映射可能因失败再次执行；外部扣款要另设幂等约束。
- **实验**：用小初始容量、大量插入放大扩容窗口，对比预估容量的尾延迟。另让第一次 compute 抛错、第二次成功，记录执行次数与最终值；不要拿采样 size 当精确进度条。

[闭卷练习 34](../exercises/34-chm-transfer.md) · ← [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) · [内容目录](../CONTENTS.md) · [02 ThreadLocal：同一个 key，为什么读到别人的请求](02-thread-local.md) →
