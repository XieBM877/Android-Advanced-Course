# 33 · ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁

← [01 HashMap：碰撞、树化、扩容与消失的 key](01-hash-map.md) · [内容目录](../CONTENTS.md) · [34 ConcurrentHashMap 扩容与计算：迁移时读者去哪找](34-chm-transfer.md) →

> **本课目标**：沿同桶竞争手推可见性、线性化点和复合操作。在仓库根目录运行 `python3 tools/study.py show 33` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

从第 01 课的 HashMap 过来，先别背“CAS + synchronized”。假设两条下载线程维护 `url → 完成次数`。换了 ConcurrentHashMap，为什么 2 万次加一仍可能只得到 1 万多？先找**单次发布点**，再看业务到底做了几次操作。

> **源码范围**：Android SDK 35 rev 1。读的是 libcore 的桶级协调实现，不是早期 Segment 分段锁。

## 先走调用链

```text
读：get → spread → tabAt → 同头命中、负 hash 特殊节点 find、普通链 next
写：put → putVal → initTable → 空桶 CAS；已迁移 helpTransfer；普通冲突锁 f 后复验
完成新插入 → addCount → 必要时启动扩容；覆盖旧值通常提前返回
```

```mermaid
sequenceDiagram
    participant A as 写者甲
    participant B as 桶槽
    participant C as 写者乙
    participant D as 头节点
    participant E as 读者
    A->>B: 读到 null
    C->>B: 也读到 null
    A->>B: CAS 发布 A 成功
    C->>B: CAS 失败，回到外层重读
    C->>D: 锁 f 并复验槽仍指向 f
    C->>D: 覆盖值或链接新节点
    E->>B: acquire 读槽后沿链查找
```

## 对着源码推演

### 1. 为什么不能把整张表都锁住？

先比较三种备选。裸 HashMap 的结构性写没有并发保护；用一把锁保护整个 map，易证明多步操作，却会让不相关的键也排队；这里选择把常见竞争限制到槽位和桶。代价是跨桶的一致性要另做协议。SDK 35 文件中仍能搜到 `Segment`，看 `609–613` 的序列化字段与下面真正的 put 热路径，不能把早期分段锁图搬过来。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:625-629`

```java
// 导读：hash 与 key 引用固定，val、next 可在插入后变化，所以读者必须能观察到更新。
static class Node<K,V> implements Map.Entry<K,V> {
    final int hash;
    final K key;
    volatile V val;
    volatile Node<K,V> next;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:758-770`

```java
// 导读：同一个数组引用并不保证各数组元素的发布语义。看清槽位的 acquire、CAS 和 release 三种动作。
@SuppressWarnings("unchecked")
static final <K,V> Node<K,V> tabAt(Node<K,V>[] tab, int i) {
    return (Node<K,V>)U.getReferenceAcquire(tab, ((long)i << ASHIFT) + ABASE);
}

static final <K,V> boolean casTabAt(Node<K,V>[] tab, int i,
                                    Node<K,V> c, Node<K,V> v) {
    return U.compareAndSetReference(tab, ((long)i << ASHIFT) + ABASE, c, v);
}

static final <K,V> void setTabAt(Node<K,V>[] tab, int i, Node<K,V> v) {
    U.putReferenceRelease(tab, ((long)i << ASHIFT) + ABASE, v);
}
```

假设 writer 填好节点后 CAS 进空槽，reader 通过相应 acquire 观察到该次发布，便能看见此前构造的内容。若后来只改 `val`，桶槽并没有再写一次，这正是还需要 volatile 字段的原因。`key` 为 final 只保证引用不换，不能挽救第 01 课中变动的 hash。

### 2. 读为什么通常不排在写者后面？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:936-949`

```java
// 导读：头节点先快判。负 hash 不是业务 hash 冲突，而是让特殊节点各自处理查找。
int h = spread(key.hashCode());
if ((tab = table) != null && (n = tab.length) > 0 &&
    (e = tabAt(tab, (n - 1) & h)) != null) {
    if ((eh = e.hash) == h) {
        if ((ek = e.key) == key || (ek != null && key.equals(ek)))
            return e.val;
    }
    else if (eh < 0)
        return (p = e.find(h, key)) != null ? p.val : null;
    while ((e = e.next) != null) {
        if (e.hash == h &&
            ((ek = e.key) == key || (ek != null && key.equals(ek))))
            return e.val;
    }
```

普通 key 的扰动值会保留非负范围。命中头节点直接返回，否则遍历可见的 next。`MOVED` 对应 ForwardingNode，`TREEBIN` 指向树的管理节点，`RESERVED` 是计算占位。树调整期间 TreeBin.find 也可能沿链读，不应推出“每次都是红黑树 O(log n)”。单个 get 看见的值不代表读取两次或迭代整张表都处于同一时刻。禁止 null 让 null 可明确表示本次未找到映射。

### 3. 把两个写者放进同一个桶

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:1014-1028`

```java
// 导读：CAS 失败没有直接宣告 put 失败，下一轮重新观察。onlyIfAbsent 只在头部命中时走这条快路。
for (Node<K,V>[] tab = table;;) {
    Node<K,V> f; int n, i, fh; K fk; V fv;
    if (tab == null || (n = tab.length) == 0)
        tab = initTable();
    else if ((f = tabAt(tab, i = (n - 1) & hash)) == null) {
        if (casTabAt(tab, i, null, new Node<K,V>(hash, key, value)))
            break;                   // no lock when adding to empty bin
    }
    else if ((fh = f.hash) == MOVED)
        tab = helpTransfer(tab, f);
    else if (onlyIfAbsent // check first node without acquiring lock
             && fh == hash
             && ((fk = f.key) == key || (fk != null && key.equals(fk)))
             && (fv = f.val) != null)
        return fv;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:1031-1047`

```java
// 导读：锁住旧的 f 不等于锁住当前桶。首行身份复验失败就不能在这条旧链上写。
synchronized (f) {
    if (tabAt(tab, i) == f) {
        if (fh >= 0) {
            binCount = 1;
            for (Node<K,V> e = f;; ++binCount) {
                K ek;
                if (e.hash == hash &&
                    ((ek = e.key) == key ||
                     (ek != null && key.equals(ek)))) {
                    oldVal = e.val;
                    if (!onlyIfAbsent)
                        e.val = value;
                    break;
                }
                Node<K,V> pred = e;
                if ((e = e.next) == null) {
                    pred.next = new Node<K,V>(hash, key, value);
```

给定容量 16、扰动后 hash 为 1 和 17。两者都进桶 1。甲先 CAS 成功；乙失败后看到甲的 f，进入锁并检查身份。若恰好扩容线程已经替换成转发节点，乙即便拿到了旧锁也必须重试。删掉 `tabAt(tab,i)==f`，乙可能把节点接在无人再查的旧链上，且自己还以为成功。

| 具体路径 | 可用来解释生效时刻的写操作 | 不是生效时刻的东西 |
|---|---|---|
| 空桶插入 | 成功的 casTabAt | 第一次读到 null |
| 普通链插入 | `pred.next = new Node(...)` | 刚获得 f 监视器 |
| 覆盖已有值 | `e.val = value` | 事后统计 size |

这里说的是这些具体分支，不是一条适用于全类所有操作的线性化证明。链长触发树化检查还要看容量：常量为 8、6、64，分别参与树化检查、拆分时退化、小表先扩容等逻辑；并非“写第 8 个必树化，删到 6 必退化”。

### 4. 为什么安全容器仍会丢计数？

```kotlin
// 教学对照：两次 get 都看到 9，两个 put 都写 10。
counts[id] = (counts[id] ?: 0) + 1
// 同一键的读改写交给一个原子操作；lambda 应短小、无外部副作用。
counts.merge(id, 1) { old, delta -> old + delta }
```

Java 可写 `counts.merge(id, 1, Integer::sum)`。高频统计也可 `computeIfAbsent` 建 LongAdder 后 increment，代价是并发 sum 不是严格瞬时快照，且若映射可被删除，计数可能落在已脱离表的旧对象上。余额扣减、跨账户转账不能因此省去事务。Kotlin 的 `getOrPut` 还需看静态接收者类型；不要把 lambda 只求值一次当通用保证。

### TreeBin 的两套链接：写者调整红黑树时，读者究竟查哪一条？

不要把第 01 课的 `HashMap.TreeNode` 直接画进这里。SDK 35 的 ConcurrentHashMap 普通槽可指向首个 Node；树槽指向一个 **TreeBin 管理节点**。它通过 `root` 找树，通过 `first` 找同一批 TreeNode 的链。`synchronized(f)` 协调桶写者，`lockState` 另行协调树读和涉及树形变动的操作。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2671-2679`

```java
// 导读：表还小，先请求 tryPresize；否则锁桶并复核槽身份。参数 n 左移一位是预估输入，不是对最终实际容量的一次性赋值。
private final void treeifyBin(Node<K,V>[] tab, int index) {
    Node<K,V> b; int n;
    if (tab != null) {
        if ((n = tab.length) < MIN_TREEIFY_CAPACITY)
            tryPresize(n << 1);
        else if ((b = tabAt(tab, index)) != null && b.hash >= 0) {
            synchronized (b) {
                if (tabAt(tab, index) == b) {
                    TreeNode<K,V> hd = null, tl = null;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2680-2691`

```java
// 导读：复制为带 prev/next 的 TreeNode，完成后把新 TreeBin 放到原槽。只有这个桶换了表示。
    for (Node<K,V> e = b; e != null; e = e.next) {
        TreeNode<K,V> p =
            new TreeNode<K,V>(e.hash, e.key, e.val,
                              null, null);
        if ((p.prev = tl) == null)
            hd = p;
        else
            tl.next = p;
        tl = p;
    }
    setTabAt(tab, index, new TreeBin<K,V>(hd));
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:2898-2917`

```java
// 导读：发现等待写者或已有写者时沿 first 链比较，否则用 CAS 增加读计数。最后一个读者撤出时可能唤醒等候的写者。
for (Node<K,V> e = first; e != null; ) {
    int s; K ek;
    if (((s = lockState) & (WAITER|WRITER)) != 0) {
        if (e.hash == h &&
            ((ek = e.key) == k || (ek != null && k.equals(ek))))
            return e;
        e = e.next;
    }
    else if (U.compareAndSetInt(this, LOCKSTATE, s,
                                 s + READER)) {
        TreeNode<K,V> r, p;
        try {
            p = ((r = root) == null ? null :
                 r.findTreeNode(h, k, null));
        } finally {
            Thread w;
            if (U.getAndAddInt(this, LOCKSTATE, -READER) ==
                (READER|WAITER) && (w = waiter) != null)
                LockSupport.unpark(w);
        }
```

```mermaid
flowchart TD
    A["槽中的 TreeBin"] --> B{"有 WRITER 或 WAITER 吗"}
    B -->|有| C["沿 first 和 next 核对 hash 与 key"]
    C -->|尚未命中且有后继| B
    B -->|无| D{"CAS 增加 READER 成功吗"}
    D -->|否| B
    D -->|是| E["从 root 进入树查找"]
    E --> F["finally 退出读状态，必要时唤醒写者"]
```

举例：R1 正借用树结构，W 正等待改树。此时 R2 到来，若它无条件加入读者，持续的读流会拉长 W 等待；本实现看见 WAITER 可以沿链检查节点。读到一半状态也可能改变，循环会重判。这种退路牺牲某次查找的比较次数，避免普通读取为树调整长期排队。它不是“整张表没有同步”，更不是对任何输入都保证 O(log m)。

**和 HashMap 逐行对照**：普通 put 在 CHM 的链表分支将 `binCount` 从 1 算起，到 1067 行比较 `>= TREEIFY_THRESHOLD`；HashMap 从 0 开始，在追加处比较 `>= TREEIFY_THRESHOLD-1`。两种代码数字不一样，已有 8 个互不相等的节点再追加一个时却都能触发这次检查。不要照搬第 01 课里小表恰好翻两轮的时间线，CHM 调的是 `tryPresize`。

## 设计模式与取舍

这里是按桶协调与乐观发布，不是整张表 lock-free。特殊节点用多态 find 隐藏树与迁移细节。关键取舍是把昂贵的全表一致性从常见单键路径拿走。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 映射结构只管引用，值内部的可变状态另管。 |
| OCP | 把计数规则放在 merge，不修改桶结构代码。 |
| LSP | 从普通 Map 换来时要审查 null 与迭代契约。 |
| ISP | 只读调用者不应获得 clear 权限。 |
| DIP | 高层依赖原子增量接口，不是裸 get/put。 |
| LoD | 不要把容量、桶顺序作为缓存业务规则。 |

## 易混点与验证

- **线程安全与事务**：`containsKey` 再 put 仍有窗口，单键首写用 putIfAbsent；跨键守恒另设边界。
- **无全局锁与无锁**：同桶更新可阻塞；get 不获取同一个监视器不代表整个算法 wait-free。
- **验证**：运行 [并发实验](../labs/README.md)，用两道线程同步点固定“都读到旧值才写”，再换成 merge。线上排障按真实 key 分布对比单热点与均匀负载的 p99，不能只测随机 key。

[闭卷练习 33](../exercises/33-chm.md) · ← [01 HashMap：碰撞、树化、扩容与消失的 key](01-hash-map.md) · [内容目录](../CONTENTS.md) · [34 ConcurrentHashMap 扩容与计算：迁移时读者去哪找](34-chm-transfer.md) →
