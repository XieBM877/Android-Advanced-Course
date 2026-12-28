# 01 · HashMap：碰撞、树化、扩容与消失的 key

[← 开始](../README.md) · [内容目录](../CONTENTS.md) · [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) →

> **这节读的是哪一版？** 主线逐行读 Android SDK 35 rev 1 的 `java.util.HashMap`，它采用 **JDK 8 引入的树桶方案**，不是 JDK 7 的纯链表实现，也不是把 Oracle JDK 8 源文件原封不动装进 Android。用 OpenJDK **8u402-b06** 对照现代算法，用 **7u80-b15** 复盘旧版并发扩容成环。后文不带版本的行号都指 SDK 35 的 `java/util/HashMap.java`。

先猜一段代码的输出。只有一个线程，没调用 `remove`，也没有别的 key 与它竞争：

```kotlin
// 教学样例：只有 id 一个主构造属性，生成的 hashCode 和 equals 都依赖它。
data class Key(var id: Int)
val k = Key(1)
val users = HashMap<Key, String>(16)
users[k] = "Ada"
k.id = 17
println(users.size)                      // 1
println(users.keys.first() === k)        // true：遍历看到的正是原对象
println(users[k])                        // null：按键查询却找不到
```

**不是对象不见了，是插入时保存的索引信息与查询时重新算出的信息不再一致。** 更反直觉的是，1 和 17 这次连桶都没换。要解释它，先把“选哪一个桶”和“桶中哪个节点才是它”拆成两道判断。

**阅读导航**：[版本](#versions) · [结构与碰撞](#structure) · [put 与 get](#put-get) · [可变 key](#mutable-key) · [扩容](#resize) · [树化](#treeify) · [退化](#untreeify) · [并发成环](#cycle) · [实验](#lab)

第一遍建议先读到可变 key，然后跑 `python3 labs/run.py hashmap`。第二遍带着实验中的 `16 → 32 → 64`、`7 + 6` 和 `A → B → A` 回来找决定每一步的源码。完整原文上下文用 `python3 tools/study.py show 01 -C 5`；[版本、源码恢复与校验](../SOURCES.md)。

<a id="versions"></a>

## 先走调用链

### 1. 先在文件里认出版本

| 观察点 | OpenJDK 7u80-b15 | OpenJDK 8u402-b06 | Android SDK 35 rev 1 |
|---|---|---|---|
| 表与冲突结构 | `Entry[]`，一个桶里是单链表 | `Node[]`，普通链或红黑树桶 | 与 8 的结构同族；方法细节有差别 |
| 普通 `put` 写入新冲突键 | `addEntry → createEntry`，插在链头 | `putVal` 的普通链分支追加到尾部 | 同样是 `putVal` 尾部追加 |
| 查找入口 | `get → getEntry`，另有 null key 路径 | `get → getNode(hash(key), key)` | `get → getNode(key)`，进方法再算 hash |
| 普通链迁移 | `resize → transfer`，逐节点头插，可能反转；可选重算 hash | `resize`，按新增的一位分成低、高两链 | 同一拆分思路，树桶另走 `TreeNode.split` |
| 关键定位 | `getEntry:457`、`transfer:589`、`addEntry:877` | `getNode:568`、`putVal:626`、`resize:678` | `getNode:572`、`putVal:630`、`resize:682` |

**源码 · OpenJDK 8u402-b06 @ d4b472ff9378**　`jdk8!jdk/src/share/classes/java/util/HashMap.java:558-558`

```java
// 导读：8u 的 get 先算 hash 再把两个参数传给 getNode。下面手机端对照只有一个参数。
return (e = getNode(hash(key), key)) == null ? null : e.value;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:561-564`

```java
// 导读：Android 这份 get 拿到的是节点。没节点和节点的 value 恰好为 null，公开返回值可以一样。
public V get(Object key) {
    Node<K,V> e;
    return (e = getNode(key)) == null ? null : e.value;
}
```

这不是根据项目 `sourceCompatibility = 1.8` 猜出来的。语言级别描述你能写什么代码，运行时类库决定实际走哪个 `HashMap`；Android 设备、Android Studio 使用的 JDK、跑 JVM 单测的 JDK 可能是三个不同环境。具体对照文件见 [OpenJDK 7u80](https://github.com/openjdk/jdk7u/blob/9fb52579b13d1026507dffaca1a8657fc79d18d9/jdk/src/share/classes/java/util/HashMap.java#L589) 和 [OpenJDK 8u402](https://github.com/openjdk/jdk8u/blob/d4b472ff937883b62f26a39c9ddf72f07f9dfff8/jdk/src/share/classes/java/util/HashMap.java#L626)。

### 2. Android 主线：所有动作都在调用线程同步执行

```text
put(k,v) → hash(k) → putVal
  ├─ 未分配表 → resize 首次分配
  ├─ 空桶 → newNode
  ├─ 已有相等键 → 覆盖 value，返回旧值，不增加 size
  ├─ 普通链未命中 → 尾插 → 够长才 treeifyBin → 表小则扩容，否则建树
  └─ 已是树桶 → putTreeVal（也可能只更新旧值）
  新增映射才走 → ++size > threshold ? resize : 结束

get(k) → getNode → 重新算 hash → 选桶 → 检查头节点
  ├─ 头未命中且有后继 → 普通链沿 next 走，或树桶 getTreeNode → find
  └─ 找到 Node 返回其 value；找不到返回 null

remove(k) → removeNode → 先找到节点 → 普通链摘链或 removeTreeNode → --size
```

```mermaid
sequenceDiagram
    participant U as 调用者
    participant K as 可变键 k
    participant M as HashMap
    participant B as 桶 1 的节点
    U->>M: put(k, Ada)
    M->>K: 此刻 hashCode 是多少
    K-->>M: 1
    M->>B: 存入 hash 1 和对 k 的引用
    U->>K: 把 id 改成 17
    U->>M: get(k)
    M->>K: 重新算 hashCode
    K-->>M: 17
    M->>B: 17 AND 15 仍然落入桶 1
    B-->>M: 节点保存的 hash 仍然等于 1
    M-->>U: 完整 hash 不同，后面没有其他节点，返回 null
```

图中的参与者是对象，不是四条线程。`HashMap` 不会收到“这个对象的字段刚变过”的通知，也没有后台线程帮它重建索引。

## 对着源码推演

<a id="structure"></a>

### 3. 数组、桶、节点、链表、红黑树分别是什么？

把表想成一排编号的抽屉。数组下标是抽屉编号，`table[i]` 只存第一个节点的引用，**不是**另建一个 `LinkedList` 或 `TreeMap` 塞进去。若两个键落进同一抽屉，节点自己通过 `next` 连起来。这叫链地址法。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:389-389`

```java
// 导读：table 是数组引用；每一格的类型允许普通 Node，也允许它的子类 TreeNode。
transient Node<K,V>[] table;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:280-291`

```java
// 导读：注意构造器里两件事：hash 复制一个 int，key 保存一个对象引用。final 不会深拷贝或冻结 key。
static class Node<K,V> implements Map.Entry<K,V> {
    final int hash;
    final K key;
    V value;
    Node<K,V> next;

    Node(int hash, K key, V value, Node<K,V> next) {
        this.hash = hash;
        this.key = key;
        this.value = value;
        this.next = next;
    }
```

```text
容量 n = 16，已有 put(1,"甲")、put(17,"乙")、put(4,"丙")

table[0] ── null
table[1] ──► Node(hash=1, key=1, value=甲) ──next──► Node(hash=17, key=17, value=乙) ──► null
table[2] ── null
table[3] ── null
table[4] ──► Node(hash=4, key=4, value=丙) ──► null
...          其他桶为空
```

这里 `size=3`，不是 16，也不是 2。16 是容量，2 是非空桶数。一次 `get(17)` 先定位桶 1，再排除头部的 1，最后才找到 17。若全部 key 都挤在同一个桶，数组再大也不能直接告诉你是哪一个。

| 字段 | 回答的问题 | 容易误会的地方 |
|---|---|---|
| `table.length` | 有多少个桶？ | 分配前 `table` 可为 null，不能直接读 length |
| `size` | 当前有多少对映射？ | 相等 key 覆盖旧值不增大 size |
| `loadFactor` | 空间与冲突如何折中？ | 默认 0.75 是调节参数，不是要求有 75% 的桶非空 |
| `threshold` | 下次何时按总量扩容？ | 首次分配前可暂存目标容量；分配后才通常是容量乘负载因子取整 |
| `modCount` | 迭代期间结构是否改变？ | 用于尽力发现结构修改，不是锁，也不观察 key 内部字段 |
| `Node.hash` | 当初用哪个完整扰动值放进来的？ | 与 `Node.hashCode()` 表示的 Entry 哈希值不是同一个概念 |

### 4. 到底什么是哈希碰撞？先算清三个数

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:335-338`

```java
// 导读：null 固定为 0。非空键先取自己的 hashCode，高 16 位无符号右移后和原值异或。
static final int hash(Object key) {
    int h;
    return (key == null) ? 0 : (h = key.hashCode()) ^ (h >>> 16);
}
```

1. `raw = key.hashCode()`：键定义的原始 32 位整数，允许不同对象给出相同整数。
2. `hash = raw ^ (raw >>> 16)`：HashMap 保存的完整扰动值。`>>>` 左边补 0；`^` 对应位不同为 1。此处不是随机化，也不能让两个完全相同的 raw 变得不同。
3. `index = (n - 1) & hash`：桶编号。`&` 只保留掩码为 1 的位。一个下标对应许多完整 hash。

**为什么掺入高位？** 容量 16 时，`n - 1 = 15 = 0b1111`，只取低四位。若 raw 是 `0x00010000`，原本低四位全 0，右移再异或得到 `0x00010001`，现在落桶 1。高位差异有机会参与小表选桶。对于 1、17 这样小的正数，高 16 位为 0，扰动不改变它们。

```text
                    扰动后的低 5 位       选桶掩码        结果
 1 = 0x00000001          00001       &    01111     =  00001  → 1
17 = 0x00000011          10001       &    01111     =  00001  → 1
```

**为什么容量取 2 的幂？** `2^p - 1` 的低 p 位连续为 1，掩码恰好得到 `[0,n)` 的下标，负 hash 也能处理。如果照搬 `& (n-1)` 却让 n=10，掩码 `1001` 只能选 0、1、8、9，六个桶永远用不到。容量翻倍时还只新增一位，第 7 节会用到。

| 输入 | 完整 hash | n=16 的桶 | `equals` | 结果 |
|---|---|---|---|---|
| `Integer` 的 1 和 17 | 1、17，不同 | 都在 1 | 不等 | **桶下标冲突**，两个节点并存 |
| `String` 的 `"Aa"` 和 `"BB"` | 都为 2112 | 都在 0 | 不等 | **完整哈希碰撞**，仍然是两个节点 |
| `"Aa"` 与 `new String("Aa")` | 都为 2112 | 都在 0 | 相等 | 同一个逻辑键，后一次普通 put 覆盖值 |

`"Aa"` 的计算是 `65 × 31 + 97 = 2112`，`"BB"` 是 `66 × 31 + 66 = 2112`。扩大表能够分开 1 和 17，却不能靠增加下标位分开这对字符串。**相等键必须有相同 hashCode，反过来不成立。** 这就是为什么既需要 hash 又需要 equals。

<a id="put-get"></a>

### 5. put 与 get：一行一行跟 1、17、17

#### 5.1 写入时先找旧键，再决定要不要新建节点

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:616-618`

```java
// 导读：public put 把 onlyIfAbsent 传成 false，因此命中已有键时允许覆盖。它自己不做桶操作。
public V put(K key, V value) {
    return putVal(hash(key), key, value, false, true);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:633-643`

```java
// 导读：p 是桶头。空表首次分配、空桶插入、头部命中、已有树桶，是进入链表循环前的四条路。
if ((tab = table) == null || (n = tab.length) == 0)
    n = (tab = resize()).length;
if ((p = tab[i = (n - 1) & hash]) == null)
    tab[i] = newNode(hash, key, value, null);
else {
    Node<K,V> e; K k;
    if (p.hash == hash &&
        ((k = p.key) == key || (key != null && key.equals(k))))
        e = p;
    else if (p instanceof TreeNode)
        e = ((TreeNode<K,V>)p).putTreeVal(this, tab, hash, key, value);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:645-656`

```java
// 导读：p 是当前节点，e 是下一个。先发现没有后继才会追加；找到相等键时保留 e 给后面的更新分支。
for (int binCount = 0; ; ++binCount) {
    if ((e = p.next) == null) {
        p.next = newNode(hash, key, value, null);
        if (binCount >= TREEIFY_THRESHOLD - 1) // -1 for 1st
            treeifyBin(tab, hash);
        break;
    }
    if (e.hash == hash &&
        ((k = e.key) == key || (key != null && key.equals(k))))
        break;
    p = e;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:658-670`

```java
// 导读：已有映射在 return oldValue 提前返回；只有真正新增才会经过下面的 ++size。modCount 也在这条新增路径上改变。
    if (e != null) { // existing mapping for key
        V oldValue = e.value;
        if (!onlyIfAbsent || oldValue == null)
            e.value = value;
        afterNodeAccess(e);
        return oldValue;
    }
}
++modCount;
if (++size > threshold)
    resize();
afterNodeInsertion(evict);
return null;
```

| 调用 | 到哪一行作决定 | 操作后桶 1 | 返回值 / size |
|---|---|---|---|
| `put(1,"甲")` | 635–636：空槽建节点 | `1:甲` | `null / 1` |
| `put(17,"乙")` | 头 hash 不同，646–647：尾插 | `1:甲 → 17:乙` | `null / 2` |
| `put(17,"丙")` | 652–654：后继命中，658–663：改值 | `1:甲 → 17:丙` | `乙 / 2` |

最后一次不会替换原来的 key 引用，只更新节点的 value。`put` 返回 null 也可能表示旧值本来就是 null，不可直接当作“这次必然新增”的证据。

#### 5.2 查询不是遍历整张表找对象

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:572-589`

```java
// 导读：第 575 行选桶，576–578 行检查第一个节点，579–586 行处理剩余节点。任一分支失败都不会换个桶碰碰运气。
final Node<K,V> getNode(Object key) {
    Node<K,V>[] tab; Node<K,V> first, e; int n, hash; K k;
    if ((tab = table) != null && (n = tab.length) > 0 &&
        (first = tab[(n - 1) & (hash = hash(key))]) != null) {
        if (first.hash == hash && // always check first node
            ((k = first.key) == key || (key != null && key.equals(k))))
            return first;
        if ((e = first.next) != null) {
            if (first instanceof TreeNode)
                return ((TreeNode<K,V>)first).getTreeNode(hash, key);
            do {
                if (e.hash == hash &&
                    ((k = e.key) == key || (key != null && key.equals(k))))
                    return e;
            } while ((e = e.next) != null);
        }
    }
    return null;
```

对 `get(17)`，头节点的 `1 == 17` 为假，故 Java `&&` 短路，不比较其 key。下一节点 `17 == 17` 为真，再比较引用，或调用查询对象的 `equals`。若桶是树，头部快速判断失败后才改走 `getTreeNode`。

把嵌套条件改写成下面的**等价教学伪代码**，只看普通节点：

```java
if (storedHash != queryHash) return NO_MATCH; // 第一关：完整 hash，不是桶号
if (storedKey == queryKey) return MATCH;      // 第二关：是否同一引用
if (queryKey == null) return NO_MATCH;        // 避免 null.equals
return queryKey.equals(storedKey) ? MATCH : NO_MATCH;
```

`null` key 的 hash 为 0，可以和整数 0 同桶，但二者不是同一个键。`map.get(k)==null` 分不清没找到与存了 null；在 key 合法稳定时可以再看 `containsKey(k)`。`containsKey` 不是全表扫描，也救不回下一节里已经失效的索引。

<a id="mutable-key"></a>

### 6. 原来的 key 为什么找不到？把对象和索引拆开画

看回开头的 Kotlin 例子。为了明确这里不是依赖 Kotlin 猜测，Java 可以把身份规则直接写出来：

```java
// 故意设计成有问题的 key。生产代码不要这样存储会变化的身份。
final class Key {
    int id;
    Key(int id) { this.id = id; }
    @Override public int hashCode() { return id; }
    @Override public boolean equals(Object other) {
        return other instanceof Key && id == ((Key) other).id;
    }
}
```

`k` 是指向某个对象 K 的变量。`put(k,"Ada")` 时，节点里保存了**一份数字和一条引用**。`k.id = 17` 是沿引用改 K 的字段，不会回头改写 Node 的 final int。

```text
刚 put 后                                    改 id 后
变量 k ───────────────┐                      变量 k ───────────────┐
                     ▼                                           ▼
桶 1 → Node.key ───► K{id=1}                桶 1 → Node.key ───► K{id=17}
         .hash = 1   （整数快照）                      .hash = 1   （没有重算）
         .value = Ada                                .value = Ada
```

**分别做四次查询**。只有这个节点，表长始终是 16，后三行都发生在原节点已保存 hash=1 的情况下。

| 当前 K.id | 查询对象 | queryHash / 桶 | 到哪一步失败或成功？ |
|---|---|---|---|
| 1 | 原引用 k | 1 / 1 | hash 相同，引用相同，返回 Ada |
| 2 | 原引用 k | 2 / 2 | 先走错桶，桶 2 为空，压根没看见旧节点 |
| 17 | 原引用 k | 17 / 1 | 走对桶，但 `1 != 17`，短路，连 `k == k` 都没执行 |
| 17 | 新建 `Key(1)` | 1 / 1 | hash 对得上，引用不同，查询键 id=1，存储引用指向的对象现在 id=17，equals 为 false |

拿 `new Key(17)` 呢？仍然先因完整 hash 不匹配被拒绝。**拿旧 id 过不了 equals，拿新 id 过不了 hash。** `size` 仍是 1，因为改字段没调用 map。遍历 `entrySet()` 沿数组和 next 访问已有节点，不要求对每个对象重新选桶，所以打印时还能看见 `id=17`。这也解释了为什么调试器里“明明有这一项”。

```mermaid
flowchart TD
    A["get 的调用对象"] --> B{"按当前 hash 选择哪个桶？"}
    B -->|"id 变为 2"| C["桶 2 为空，直接未命中"]
    B -->|"id 变为 17"| D["仍然走桶 1"]
    D --> E{"节点 hash 1 等于查询 hash 17 吗？"}
    E -->|否| F["跳过引用和 equals 比较"]
    F --> G["没有后继，返回 null"]
    B -->|"另建 Key 1"| H["桶 1 且 hash 相同"]
    H --> I["不同对象，当前 1 不等于 17，仍未命中"]
```

#### 6.1 三个看似能修复的动作

| 动作 | 为什么不可靠 |
|---|---|
| 改完之后 `remove(k)` | `remove` 也用当前 hash 起步（804、821–839 行），同样找不到旧节点 |
| 再 `put(k,"new")` | 旧节点未匹配，可能再建一个保存 17 的节点。两个节点的 key 都指向 K，`size` 变成 2；删掉新节点后旧节点仍在 |
| 等它扩容、换 ConcurrentHashMap | 现代 resize 按节点保存的 hash 拆分，不重新问 K；并发容器也要求键的身份稳定 |

在这个受控单节点例子里改回 id=1 可以再次取到 Ada，这只是证明诊断的实验，**不是**建议依赖的恢复手段。对象作为 key 期间，改变影响 equals 的信息会破坏 Map 的使用前提，不能要求任何实现给出某个固定的错误结果。

#### 6.2 怎么设计才不会出错？

```kotlin
// 推荐：用不可变的业务 ID 做索引，可变资料作为 value。
data class User(val id: Long, var nickname: String)
val user = User(1, "Ada")
val byId = hashMapOf(user.id to user)
user.nickname = "Grace"                       // 不影响 key 1L
check(byId[1L]?.nickname == "Grace")
```

Java 同样优先 `Map<Long, User>`，自定义键则确保 equals、hashCode 使用相同且稳定的身份字段。Kotlin 的 `==` 是结构比较，`===` 是引用比较；Java 源码里对象的 `==` 是引用比较。`val tags: MutableList<String>` 只固定列表引用，列表内容仍可能改变生成的 hashCode。反过来，改一个不参与键身份、比较次序的显示字段，不会凭空让普通哈希查找失效。

需要更换 ID 时，在旧键仍有效时先删除旧映射，再用新的不可变键插入，并处理新 ID 已存在的冲突。已损坏的缓存应先停止写入，按可信数据重新建表，必要时遍历现有条目按稳定 ID 去重，核对后再替换。不要在仍有读写者时边遍历边修，也不要把这个问题误诊为扩容成环。

<a id="resize"></a>

### 7. 扩容：为什么 16 变 32 时有的节点只移动 16 格？

#### 7.1 两种压力，一个 resize 入口

- **全表太满**：普通 `put` 新增映射后检查 `++size > threshold`。默认容量 16、负载因子 0.75，阈值为 12。没有其他扩容触发时，第 **13** 个不同键才触发，不是第 12 个；覆盖已有键不触发这条判断。
- **局部太挤**：某一条链太长，但容量小于 64 时，`treeifyBin` 先要求扩容，即使其他桶几乎全空。下一节就会出现 size=9 时扩容。
- **首次分配也叫 resize**：第一次放入数据前可能根本没有数组。看到方法进入一次不等于已经搬过一次家。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:453-455`

```java
// 导读：带预估容量的构造器先把目标容量放进 threshold。tableSizeFor 在 376–378 行把普通正容量向上取到 2 的幂。
    this.loadFactor = loadFactor;
    this.threshold = tableSizeFor(initialCapacity);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:687-701`

```java
// 导读：已有数组通常翻倍；尚无数组时区分指定初始容量和无参默认值。达到容量上限则直接返回旧表。
if (oldCap > 0) {
    if (oldCap >= MAXIMUM_CAPACITY) {
        threshold = Integer.MAX_VALUE;
        return oldTab;
    }
    else if ((newCap = oldCap << 1) < MAXIMUM_CAPACITY &&
             oldCap >= DEFAULT_INITIAL_CAPACITY)
        newThr = oldThr << 1; // double threshold
}
else if (oldThr > 0) // initial capacity was placed in threshold
    newCap = oldThr;
else {               // zero initial threshold signifies using defaults
    newCap = DEFAULT_INITIAL_CAPACITY;
    newThr = (int)(DEFAULT_LOAD_FACTOR * DEFAULT_INITIAL_CAPACITY);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:702-710`

```java
// 导读：新阈值还没算出时按新容量和 loadFactor 计算。分配的是更长的引用数组，不是复制出一批新业务对象。
if (newThr == 0) {
    float ft = (float)newCap * loadFactor;
    newThr = (newCap < MAXIMUM_CAPACITY && ft < (float)MAXIMUM_CAPACITY ?
              (int)ft : Integer.MAX_VALUE);
}
threshold = newThr;
@SuppressWarnings({"rawtypes","unchecked"})
Node<K,V>[] newTab = (Node<K,V>[])new Node[newCap];
table = newTab;
```

`new HashMap<>(10)` 构造结束：数组尚未分配，`threshold=16`；第一次放入：`capacity=16`，`threshold=12`。无参构造开始时 `threshold=0`，第一次放入也得到 16 和 12。若预估要存 100 条且分布正常，`new HashMap<>(100)` 首次数组为 128，阈值 96，仍可能扩。按 `ceil(100 / 0.75) = 134` 作为容量提示，向上取到 256，阈值为 192。换来的是更多空槽和更高的遍历成本，不能无限预留。

#### 7.2 用一条真实碰撞链证明拆分规则

先放入整数 1、17、33、49，再放入 2 到 9，共 12 个键。此时 1、17、33、49 都在桶 1。再覆盖键 1，仍是 12 个。最后插入键 10，**是这个第 13 个映射触发扩容**。四个冲突键自己不会把默认表撑到 32。

```text
旧长度 16：掩码 01111，只看低 4 位
新长度 32：掩码 11111，多看第 5 位
新增的那一位就是 oldCap = 10000（二进制）= 16（十进制）
```

| 已存 hash | 低 6 位二进制 | `hash & 15` | `hash & 16` | `hash & 31` |
|---|---|---:|---:|---:|
| 1  | `000001` | 1 | 0 | 1 |
| 17 | `010001` | 1 | 16 | 17 |
| 33 | `100001` | 1 | 0 | 1 |
| 49 | `110001` | 1 | 16 | 17 |

对于 2 的幂 `n`，`2n-1 = (n-1) | n`，两部分没有重叠的 1。因此 `hash & (2n-1)` 等于 **旧下标 + (hash & n)**。新增位只有 0 和 n 两种结果。一倍扩容不需要把旧桶里的节点分到任意位置，只需要分两个去向。

```mermaid
flowchart LR
    A["旧桶 1：1 → 17 → 33 → 49"] --> B{"已存 hash AND 16"}
    B -->|0| C["低链 lo：1 → 33"]
    B -->|16| D["高链 hi：17 → 49"]
    C --> E["新桶 j = 1"]
    D --> F["新桶 j + oldCap = 17"]
```

**源码 · OpenJDK 8u402-b06 @ d4b472ff9378**　`jdk8!jdk/src/share/classes/java/util/HashMap.java:721-722`

```java
// 导读：这是 8u402 的原文。先保存旧 next，再看新增位；不是重新调用业务 key 的 hashCode。
next = e.next;
if ((e.hash & oldCap) == 0) {
```

**源码 · OpenJDK 8u402-b06 @ d4b472ff9378**　`jdk8!jdk/src/share/classes/java/util/HashMap.java:726-727`

```java
// 导读：低位组已有尾巴时，当前节点接在尾巴后面，再把尾指针移过来。这和第 10 节的 7u 头插相反。
    loTail.next = e;
loTail = e;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:714-720`

```java
// 导读：回到 Android 主线，单节点直接重算下标，树桶走 split，只有普通多节点桶才进入下列分组。
if ((e = oldTab[j]) != null) {
    oldTab[j] = null;
    if (e.next == null)
        newTab[e.hash & (newCap - 1)] = e;
    else if (e instanceof TreeNode)
        ((TreeNode<K,V>)e).split(this, newTab, j, oldCap);
    else { // preserve order
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:724-740`

```java
// 导读：loHead、hiHead 记住两条新链的开头；loTail、hiTail 用来在常数时间追加。next 保留未处理的旧后继。
do {
    next = e.next;
    if ((e.hash & oldCap) == 0) {
        if (loTail == null)
            loHead = e;
        else
            loTail.next = e;
        loTail = e;
    }
    else {
        if (hiTail == null)
            hiHead = e;
        else
            hiTail.next = e;
        hiTail = e;
    }
} while ((e = next) != null);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:741-748`

```java
// 导读：两组尾巴分别断开。否则如果低链尾 33 仍指向 49，桶 1 就会错误地串进桶 17 的节点。
if (loTail != null) {
    loTail.next = null;
    newTab[j] = loHead;
}
if (hiTail != null) {
    hiTail.next = null;
    newTab[j + oldCap] = hiHead;
}
```

顺序是 `lo: 1 → 33`、`hi: 17 → 49`，每组内部保留迁移前的**相对**次序。并不保证整张 `HashMap` 按插入顺序遍历。这里重算的是桶下标，没再找 key 要 hashCode；第 6 节的旧节点仍带着 1，不会因“重新散列”神奇地修成 17。

一次普通链迁移要扫描旧数组并处理节点，成本约为 `O(旧容量 + 节点数)`，一次 `put` 因此可能明显比前几次慢。均匀分布、正常负载下，容量倍增让多次写入的均摊成本接近常数；树桶重建和昂贵的业务 `equals` 需另计。Android 主线程批量填表时，先通过 trace 确认尖峰在 resize、分配还是业务键计算，再决定是否预估容量或把建表移到后台。

<a id="treeify"></a>

### 8. 树化：为什么常量是 8，第 8 个却还没变树？

#### 8.1 看普通 put 的循环变量，不只记常量名

SDK 35 第 259、266、274 行分别定义 `TREEIFY_THRESHOLD=8`、`UNTREEIFY_THRESHOLD=6`、`MIN_TREEIFY_CAPACITY=64`。8 衡量单桶情况，64 衡量整张数组的长度，6 要留到**树桶拆分**时才用。它们不是三个连续的 size 阈值。

回看 645–649 行：`p` 从头节点开始，`binCount` 从 0 开始。原有链长为 L，走到最后一个旧节点时，计数是 `L-1`。先追加新节点，再判 `binCount >= 8-1`。所以普通 `put` 的新键要满足 `L-1 >= 7`，即 **之前至少有 8 个，追加第 9 个才第一次尝试**。在已有节点上覆盖 value 根本不进追加分支。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:760-777`

```java
// 导读：进入 treeifyBin 只代表尝试。若表太小就 resize 并结束本次处理；否则把旧节点替换成 TreeNode，连好 prev/next 后才真正建树。
final void treeifyBin(Node<K,V>[] tab, int hash) {
    int n, index; Node<K,V> e;
    if (tab == null || (n = tab.length) < MIN_TREEIFY_CAPACITY)
        resize();
    else if ((e = tab[index = (n - 1) & hash]) != null) {
        TreeNode<K,V> hd = null, tl = null;
        do {
            TreeNode<K,V> p = replacementTreeNode(e, null);
            if (tl == null)
                hd = p;
            else {
                p.prev = tl;
                tl.next = p;
            }
            tl = p;
        } while ((e = e.next) != null);
        if ((tab[index] = hd) != null)
            hd.treeify(tab);
```

取整数键 `1 + 64 * i`，i 从 0 开始，即 `1,65,129,193,257,321,385,449,513,577,641`。它们都小于 65536，扰动后不变；容量不超过 64 的这些表里，低位始终是 1。普通 `put`、初始容量提示 16、无其他键：

| 本次插入 | 插入前链长 | 到达旧尾时 binCount | 执行动作 | 结束时的桶 |
|---|---:|---:|---|---|
| 第 8 个，449 | 7 | 6 | `6 < 7`，只追加 | 容量 16，8 个 Node |
| 第 9 个，513 | 8 | 7 | 尝试树化，16 小于 64，先扩 | 容量 32，9 个 Node |
| 第 10 个，577 | 9 | 8 | 再次尝试，32 仍小于 64 | 容量 64，10 个 Node |
| 第 11 个，641 | 10 | 9 | 再次尝试，此时已有 64 个桶 | 容量 64，11 个 TreeNode |

若一开始是 `new HashMap<>(64)`，上述相同输入在第 9 个就树化。若前面扩容已经把链拆散，也可能永远不树化。**到达 64 不会后台扫描所有长链自动建树。** 这三个结论只针对给定路径和输入。

> 进阶反例：不要把“第 9 个”当成 `Map` 的 API 承诺。SDK 35 的 `computeIfAbsent` 在 1213–1221 行对每个未匹配旧节点计一次，1242–1244 行另行插入并比较 `>=7`。容量已足够、原链 7 个、函数返回非空新值时，第 8 个就可能进入树化。回答前先说清方法、版本和旧桶长度。

#### 8.2 为什么不从第一个节点开始就建红黑树？

短链只需几个相等判断。树节点还要维护父子、颜色、前驱，分配、旋转和指针访问都有成本。源码 178–199 行用均匀散列下的近似分布说明，一般负载下超长链并不常见；这只是模型，不是对偏斜业务 key 的保证。小表上的拥挤可能只是掩码位数不够，先扩容还能同时改善其他桶。大表仍挤在一起才值得为单桶建树。

**8、6、64 是实现取舍，不是数学上唯一最优的数字。** 使用不同进入和退出条件，有助于减少边界附近的反复转换。比较方案时要让负载覆盖均匀整数、低位相同、完整哈希相同三组，而不是只跑随机 ID。

#### 8.3 树化改变了哪些指针？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:1964-1969`

```java
// 导读：TreeNode 仍通过父类继承 Node 的 hash、key、value、next，另有树链接、prev 和颜色。prev 不是 parent。
static final class TreeNode<K,V> extends LinkedHashMap.Entry<K,V> {
    TreeNode<K,V> parent;  // red-black tree links
    TreeNode<K,V> left;
    TreeNode<K,V> right;
    TreeNode<K,V> prev;    // needed to unlink next upon deletion
    boolean red;
```

普通链的 `Node` 不能靠改一个标记就变成 `TreeNode`。`replacementTreeNode` 为原映射创建能承载树关系的新节点；`prev/next` 仍在，便于迭代、删除和拆分。此时同时存在**同一批节点的两种连接关系**，不是多存了一份独立的 Map。源码 `treeify` 随后逐个把节点放入树中：

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2083-2093`

```java
// 导读：先按完整 hash 决定左右；hash 相同才尝试合适的 Comparable，无法区分时用 tieBreakOrder 选插入方向。
for (TreeNode<K,V> p = root;;) {
    int dir, ph;
    K pk = p.key;
    if ((ph = p.hash) > h)
        dir = -1;
    else if (ph < h)
        dir = 1;
    else if ((kc == null &&
              (kc = comparableClassFor(k)) == null) ||
             (dir = compareComparables(kc, k, pk)) == 0)
        dir = tieBreakOrder(k, pk);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2095-2103`

```java
// 导读：找到空位先挂到父节点，再调用 balanceInsertion。旋转后根可能改变，所以要接收返回的新 root。
TreeNode<K,V> xp = p;
if ((p = (dir <= 0) ? p.left : p.right) == null) {
    x.parent = xp;
    if (dir <= 0)
        xp.left = x;
    else
        xp.right = x;
    root = balanceInsertion(root, x);
    break;
```

**具体旋转一次**。以刚才那条链建树时处理的前三个节点为例（不是说 3 个节点就触发树化）。1 先做黑根，65 比 1 大，做右侧红子；129 又更大，若直接挂在 65 右边，就有红父红子。这里叔节点为空，按黑色处理，属于右右形。

```text
插入第三个树节点后，尚未修复             以 1 为支点左旋，并配合变色
       1 黑                                  65 黑
          ╲                                 ╱     ╲
          65 红                          1 红     129 红
             ╲
             129 红  ← 连续红色
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2424-2429`

```java
// 导读：对应右右分支：父染黑、祖父染红、祖父处左旋。左右镜像的情形方向相反。
if (xp != null) {
    xp.red = false;
    if (xpp != null) {
        xpp.red = true;
        root = rotateLeft(root, xpp);
    }
```

为什么转完仍能查？中序关系依旧是 `1 < 65 < 129`，变化的是树高和父子关系。红黑树要求根黑、空叶按黑、不能有连续红节点、从同一节点到各空叶的路径黑节点数相同。若此时再加 193，父 129 和叔 1 都红，就先把父叔染黑、祖父染红，再向上修复，根最终为黑；并非每次插入必旋转。建完后 `moveRootToFront` 通常把根放到桶首，找树根必要时也能沿 `parent` 向上走。

#### 8.4 树化之后，get 就一定 O(log m) 吗？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2020-2037`

```java
// 导读：同 hash 先核验身份。不能靠比较关系决定方向时，第 2034 行可能先找右子树，没有才继续左子树。
if ((ph = p.hash) > h)
    p = pl;
else if (ph < h)
    p = pr;
else if ((pk = p.key) == k || (k != null && k.equals(pk)))
    return p;
else if (pl == null)
    p = pr;
else if (pr == null)
    p = pl;
else if ((kc != null ||
          (kc = comparableClassFor(k)) != null) &&
         (dir = compareComparables(kc, k, pk)) != 0)
    p = (dir < 0) ? pl : pr;
else if ((q = pr.find(h, k, kc)) != null)
    return q;
else
    p = pl;
```

`m` 是这个桶内的元素数。红黑树高度为 `O(log m)`，当 hash 或比较关系能指路时，查找只走一条路径。但如果同 hash 的键不能有效排序，查询一个**相等但不同引用**的对象时，不能照搬插入时的对象身份顺序，否则可能找错子树。这时可能访问许多节点，最坏可到 `O(m)`。**树高有界不等于本次只查一条根到叶的路径。**

<a id="untreeify"></a>

### 9. 退化：同样剩 7 个节点，为什么有时是树，有时是链？

先问发生了什么操作。**扩容拆分**已经要遍历节点，顺手有准确计数；**单次删除**不想为了数一遍再扫描整个桶，采用不同的结构判断。把前者的 6 套给后者，就是最常见的误读。

#### 9.1 resize 拆树：两边分别看数量

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2300-2310`

```java
// 导读：lc、hc 是拆分后各组的数量。沿 next 走，按旧长度对应的 bit 决定分组，和普通链使用相同的分桶原理。
int lc = 0, hc = 0;
for (TreeNode<K,V> e = b, next; e != null; e = next) {
    next = (TreeNode<K,V>)e.next;
    e.next = null;
    if ((e.hash & bit) == 0) {
        if ((e.prev = loTail) == null)
            loHead = e;
        else
            loTail.next = e;
        loTail = e;
        ++lc;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2322-2338`

```java
// 导读：每一侧单独判断。小于等于 6 转普通链，更多则保留树节点；若确实分成两组，较大组要重新建立树关系。
if (loHead != null) {
    if (lc <= UNTREEIFY_THRESHOLD)
        tab[index] = loHead.untreeify(map);
    else {
        tab[index] = loHead;
        if (hiHead != null) // (else is already treeified)
            loHead.treeify(tab);
    }
}
if (hiHead != null) {
    if (hc <= UNTREEIFY_THRESHOLD)
        tab[index + bit] = hiHead.untreeify(map);
    else {
        tab[index + bit] = hiHead;
        if (loHead != null)
            hiHead.treeify(tab);
    }
```

**手推一棵树拆成 7 + 6。** 初始容量 64，放入 `1 + 64*i`，i 从 0 到 12。13 个键都在桶 1，其中第 9 个已触发树化。再放 2 到 36 这 35 个无关键，达到 48 条但不扩；再放 37，达到 49，触发 64 → 128。

| `hash & 64` | 对应的键（按数字列出，非遍历顺序） | 目标位置 | 结果 |
|---|---|---|---|
| 0 | 1、129、257、385、513、641、769 | 1 | 7 个，仍是树 |
| 64 | 65、193、321、449、577、705 | 65 | 6 个，转为普通链 |

为什么只有 7 个还能是树？它是**原来已成树的大桶拆出来的部分**，此时问的是“是否退回”，不是“从链表开始要不要建树”。

#### 9.2 普通 remove：看形状，不是看 `size == 6`

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:844-851`

```java
// 导读：已经匹配到要删的节点后，普通桶只要换桶头或跳过目标；树桶要同时维护两套关系。删除成功后才减少 size。
if (node instanceof TreeNode)
    ((TreeNode<K,V>)node).removeTreeNode(this, tab, movable);
else if (node == p)
    tab[index] = node.next;
else
    p.next = node.next;
++modCount;
--size;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2195-2212`

```java
// 导读：先从桶链摘除，再在树结构正式删除和再平衡之前检查 root 形状。这里没有数完整桶，更没有拿全表 size 去比 6。
if (pred == null)
    tab[index] = first = succ;
else
    pred.next = succ;
if (succ != null)
    succ.prev = pred;
if (first == null)
    return;
if (root.parent != null)
    root = root.root();
if (root == null
    || (movable
        && (root.right == null
            || (rl = root.left) == null
            || rl.left == null))) {
    tab[index] = first.untreeify(map);  // too small
    return;
}
```

对普通 `map.remove(k)`，804 行把 `movable` 传为 true。沿条件从左往右读：非空根没有右孩子，或者没有左孩子，或者左孩子没有左孩子，都能触发这里的“小树”路径。否则继续红黑树删除，必要时由 `balanceDeletion` 调整颜色与结构。注意检查发生的时点，不是把删除后节点数拿来查表。`Iterator.remove()` 的 1619 行传 false，不能把它等同于普通 remove 的可移动路径。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:2115-2126`

```java
// 导读：退化沿 next 逐个创建普通节点并尾接；不会把仍存活的业务键值清空。整张数组也不会因为这次删除而自动缩容。
final Node<K,V> untreeify(HashMap<K,V> map) {
    Node<K,V> hd = null, tl = null;
    for (Node<K,V> q = this; q != null; q = q.next) {
        Node<K,V> p = map.replacementNode(q, null);
        if (tl == null)
            hd = p;
        else
            tl.next = p;
        tl = p;
    }
    return hd;
}
```

**反证实验**：对两个同样的 9 节点树桶（容量 64，键为 1、65、…、513），一份从最小键删，一份从最大键删。本机 JDK 17.0.14 和 22.0.2 上，前者在剩 **7** 个时首次变回普通链，后者在剩 **3** 个时才变回。这个观察用于否定“直接删到 6 一定退化”，不是提出另一个固定阈值，也不是 Android 真机实测。

<a id="cycle"></a>

### 10. JDK 7 并发扩容：为什么会「卡死」，却不是死锁？

**先区分现象和原因。** 经典故障是没有同步地修改同一批 `Entry.next`，链表出现环。读者一直在运行，却永远走不到 null。这是死循环，不需要任何线程持有锁。真正的 deadlock 则需要形成无法解除的等待关系，例如甲持有锁 L1 等 L2，乙持有 L2 等 L1。

#### 10.1 先看单线程：头插怎样反转一条链？

从这里到 10.2 只看 **OpenJDK 7u80-b15**，不要把第 7 节的 `loTail`、`hiTail` 带进来。本版普通 `put` 的 `addEntry` 在 877–885 行判断：新增前 `size >= threshold` 且目标桶非空才沿该路径扩容；`createEntry` 在 895–899 行把新节点放到链头。真正导致这次反转的是**迁移时也头插**。

`resize` 在 580–583 行先分配新数组，执行 `transfer`，之后才把 `table` 指向自己的新数组。`transfer` 的关键步骤分两段读：

**源码 · OpenJDK 7u80-b15 @ 9fb52579b13d**　`jdk7!jdk/src/share/classes/java/util/HashMap.java:593-593`

```java
// 导读：e 是正要搬走的旧节点。先把旧后继保存在线程自己的局部变量 next 中，否则马上改写指针后就找不到余下的链了。
Entry<K,V> next = e.next;
```

中间的 594–597 行处理可选的 rehash 并计算新下标 i。为了只观察指针，以下假定未切换散列策略，A、B 在新表里仍进同一桶。

**源码 · OpenJDK 7u80-b15 @ 9fb52579b13d**　`jdk7!jdk/src/share/classes/java/util/HashMap.java:598-600`

```java
// 导读：让 e 指向新桶当前的头，再把 e 自己变成新头，最后按之前保存的后继继续。被改的是旧节点对象，不是节点副本。
e.next = newTable[i];
newTable[i] = e;
e = next;
```

单线程处理 `A → B → null`：先取 A，目标桶原来为空，因此 `A.next=null`，新头 A；再取 B，`B.next=A`，新头 B。得到 `B → A → null`。**头插单独使用不会制造环**，反转只是下一次竞态所需的条件。

#### 10.2 再看两个线程：两个新数组，为什么还能互相干扰？

设旧表已达到扩容条件，两个写者都已进入同一次容量变化的 `transfer`，并从旧桶读到 A。只画这一桶；假设 A、B 最终内部 hash 分别为 1、33，旧长度 16，新长度 32，仍都在 1 号桶。这里说的是 **7u 已经算好的内部 hash**，不是断言 7u 对整数键采用 8u 的扰动公式。

```text
T1 的新数组 N1：槽 1 = null       T2 的新数组 N2：槽 1 = null
T1 的局部 e ───┐
               ├──► A ──next──► B ──next──► null
T2 的局部 e ───┘
```

`e`、`next`、新数组引用是线程各自的局部值，**`e.next` 却是共享堆上那个对象的字段**。用下面这张表逐行改指针。`N1[1]`、`N2[1]` 两列只记本线程新数组的头引用，不表示各自拥有独立节点。

| 步 | 执行动作 | A.next | B.next | N1[1] | N2[1] |
|---|---|---|---|---|---|
| 0 | 两个线程都从 A 开始 | B | null | null | null |
| 1 | T1 读 `e=A, next=B`，停在 593 行之后 | B | null | null | null |
| 2 | T2 搬 A，保存 B，A 插到自己的空桶 | null | null | null | A |
| 3 | T2 搬 B，先读到 B 的原后继 null，再令 `B.next=A` | null | A | null | B |
| 4 | T1 恢复，搬 A 到 N1；按步骤 1 的局部 next 转去 B | null | A | A | B |
| 5 | T1 在 B 上重新读 `next=B.next`，读到 T2 写的 **A**；头插 B，下一轮又要处理 A | null | A | B | B |
| 6 | T1 再次处理 A，先保存 null，再执行 `A.next=N1[1]`，于是 A 指向 B | B | A | A | B |

```mermaid
sequenceDiagram
    participant X as T1 的局部状态
    participant S as 共享节点 A 和 B
    participant Y as T2 的局部状态
    X->>S: e 为 A，缓存旧后继 B 后暂停
    Y->>S: 搬 A 再搬 B，使 B.next 指向 A
    X->>S: 继续搬 A，按缓存后继来到 B
    X->>S: 读取 B.next，意外回到 A
    X->>S: 再搬 A，令 A.next 指向新头 B
    S-->>X: A 和 B 互相指向，局部 next 却已是 null
```

最容易漏的一步是第 6 步：**T1 本次迁移甚至可以正常结束**。它先拿到了 `next=null`，再把 `A.next` 指回 B。环留在数据结构中，未必卡在制造环的线程上。

```text
发布后的桶 1 ──► A ──next──► B
                 ▲          │
                 └──next────┘
```

随后另一线程 `get(X)`，X 的内部 hash 为 65，`65 & 31 = 1`，但和 A、B 都不匹配。7u 的 `getEntry` 463–470 行只检查当前节点是否为空、是否匹配，然后沿 `next` 继续。既没有匹配项也永远走不到 null，路径变成 `A → B → A → B …`。**查 A 可能第一步就返回，查其他桶也可能一切正常。** 这就是为什么有些请求能用、有些会卡。

#### 10.3 JDK 8 之后能否不用同步？

不能。普通链迁移改成分组保序尾接，不再按上述 7u 头插反转过程构造这个特定故障。它没有增加多写者互斥、原子发布或一致快照。例如 Android 635–636 行，线程甲、乙都先看见同一空槽，各自新建一个节点并写回，后写者可能覆盖先写者。即便两个 key 不相等，也能丢掉一条映射，根本不需要扩容。

| 现象 | 更值得先查什么 | 如何验证 |
|---|---|---|
| 同一旧版线程持续消耗 CPU，反复采样都在同一查找循环 | 7u 链表成环、异常长链、业务 `equals` 很慢 | 连续栈与 CPU 采样，检查对象身份是否在有限步内重复；单张栈不能证明环 |
| 线程长期阻塞，甲等乙、乙等甲 | 真正的锁等待环，包括业务在 `equals/hashCode` 内拿锁 | 画出线程、持有锁、等待锁的闭环；JVM 可看线程转储，Android 结合线程栈与 trace |
| `size` 不对、遍历可见但查询丢失 | 先排除可变 key，再查并发结构性写 | 单线程还原 hash 前后值；确认所有访问是否遵守同一同步协议 |

**怎么选修复方案？** 单线程私有状态用普通 `HashMap`。构造完成后安全发布、之后不再修改的表可供多线程读取。共享可变映射的单键更新看 [33 · ConcurrentHashMap](33-chm.md)，但 `get` 后 `put` 不会自动成为一次原子操作。若用 `Collections.synchronizedMap`，就不要绕过包装器，迭代和需要原子性的多步操作要共同遵循同一锁协议。跨 key 的一致性另行设计。`ConcurrentModificationException` 只是尽力发现部分误用，既不是同步策略，也不保证每次出错都会抛。

## 设计模式与取舍

**为什么同一张表能换桶形态而不改业务调用？** `Map` 对外暴露键值语义，`HashMap` 在内部复用查找规则，按情况切换节点结构。`newNode`、`replacementTreeNode`、`replacementNode` 是创建钩子，`afterNodeAccess`、`afterNodeInsertion`、`afterNodeRemoval` 给 `LinkedHashMap` 等实现留下维护额外关系的位置。这些是工厂方法与模板钩子的具体例子，不必把每一次 if 都叫设计模式。

| [六项原则](../DESIGN.md) | 用本课的失败案例检验 |
|---|---|
| SRP | 用户 ID 管身份，昵称管展示。若改昵称导致索引变动，把这两种职责拆开。 |
| OCP | 新增键类型只需满足稳定的相等与哈希契约；带顺序的实现借节点钩子增加维护逻辑。 |
| LSP | 换成并发容器前检查 null、迭代和原子语义；`Comparable` 的顺序也不能替代 Map 的相等契约。 |
| ISP | 只需按 ID 查询的界面拿查询能力即可，无需获得整张表和修改入口。 |
| DIP | 业务若要“只创建一次”，定义清楚原子边界并提供相应接口，不把裸 `containsKey` 加 `put` 当成保证。 |
| LoD | 下标、树根、`next` 和容量只用于精读、测试和诊断，生产 UI 不应依赖这些内部细节。 |

## 易混点与验证

<a id="lab"></a>

### 11. 亲手跑一遍，能解释每个数字才算读懂

在仓库根目录运行：

```bash
python3 labs/run.py hashmap
python3 tools/study.py show 01 -C 5
```

[HashMapLab.java](../labs/HashMapLab.java) 的前几组实验在本机 JDK 上读真实 `HashMap` 的数组与节点；最后一组是**独立、固定交错的 7u 指针模型**，不用概率碰撞线程，也不让进程真的陷入无限循环。详细运行条件见 [实验说明](../labs/README.md)。本机 JDK 22.0.2 的观察摘要如下：

```text
id=1   bucket=1  node.hash=1  sameKey=true  get=Ada   size=1
id=2   bucket=2  node.hash=1  sameKey=true  get=null  size=1
id=17  bucket=1  node.hash=1  sameKey=true  get=null  size=1
id=1   bucket=1  node.hash=1  sameKey=true  get=Ada   size=1

put #8   capacity=16  bin=Node
put #9   capacity=32  bin=Node
put #10  capacity=64  bin=Node
put #11  capacity=64  bin=TreeNode
```

在 IDE 调试时，给当前 JVM 挂上**对应版本**的源码，不要拿 SDK 35 行号去点桌面 JDK；有条件断点时只暂停自己的测试 map，避免全局 HashMap 断点频繁触发。

| 想证明的结论 | 断点 | 暂停后看什么 |
|---|---|---|
| 同一引用为什么没命中 | `getNode` 桶头判断 | 当前 hash、`first.hash`、`first.key == key`。用 `id=17` 观察短路 |
| 第几次尝试树化 | `putVal` 追加新节点后、`treeifyBin` 开头 | `binCount`、旧 `size`、`tab.length`；此时最后的 `++size` 还未执行 |
| 为什么 1、33 留下，17、49 移动 | `resize` 分链处 | `oldCap`、`e.hash & oldCap`、两条链各自的尾指针 |
| 退化是不是固定 6 个 | `TreeNode.split` 与 `removeTreeNode` | 前者看 `lc/hc`，后者看 `movable`、`root.right`、`root.left.left`，先判断左孩子非空 |
| 7u 的环在哪里形成 | 实验的 `Transfer.readNext` 与 `prepend` | 区分 `saved` 和 `current.next`；在 T1 第三次搬节点、再次处理 A 之前画出两个新桶头 |

**最后一个自检**：为什么换成 `ConcurrentHashMap` 能解决部分并发覆盖，却解决不了开头的 `id=17`？带着这个问题接着读下一课。

[闭卷练习 01](../exercises/01-hash-map.md) · [← 开始](../README.md) · [内容目录](../CONTENTS.md) · [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) →
