# 01 · HashMap：原来的 key 为什么找不到了

[← 开始](../README.md) · [内容目录](../CONTENTS.md) · [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) →

> **本课目标**：先从集合入手，能手算桶号、说明 equals 和 hashCode 契约。在仓库根目录运行 `python3 tools/study.py show 01` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

把用户对象放进缓存，改了昵称，拿**同一个引用**却取不到数据。先记一句话：`equals` 像核对证件，`hash` 像选抽屉。先去错了抽屉，根本没有核对证件的机会。本课读 Android 的 `java.util`，不是猜测桌面 JDK 的具体布局。

## 先走调用链

```text
调用线程：put → hash → putVal → 空桶建 Node，已有桶查找并更新或追加
同一线程稍后：get → getNode → 重新算 hash → 定位桶 → 比 hash → 比引用或 equals
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as HashMap
    participant C as 桶
    participant D as 键对象
    A->>B: put 保存旧 hash
    B->>C: 按掩码选位置
    A->>D: 修改参与 hash 的字段
    A->>B: get 重新计算
    B->>C: 先比完整 hash 再比 equals
    C-->>A: 即使同一引用也可能未命中
```

## 对着源码推演

读完直接接 [33 · ConcurrentHashMap 读写](33-chm.md) 和 [34 · 协作扩容](34-chm-transfer.md)。先保留一个问题：把这个表换成并发容器，可以修好可变 key 吗？再对照两个实现的查找条件。

### 1. 同一个对象为什么能算出两条路径？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:335-338`

```java
// 导读：高 16 位也参与低位选桶；这不是加密，也不能消除冲突。
static final int hash(Object key) {
    int h;
    return (key == null) ? 0 : (h = key.hashCode()) ^ (h >>> 16);
}
```

`>>>` 用零补高位。长度 16 时掩码是二进制 `1111`，只留下低四位；若两个原始值只在高 16 位不同，异或能让差异有机会影响下标。`null` 走 0，但桶 0 也可能装其他 key。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:633-641`

```java
// 导读：注意 newNode 接收此刻的 hash。之后改 key 不会自动搬迁这个节点。
if ((tab = table) == null || (n = tab.length) == 0)
    n = (tab = resize()).length;
if ((p = tab[i = (n - 1) & hash]) == null)
    tab[i] = newNode(hash, key, value, null);
else {
    Node<K,V> e; K k;
    if (p.hash == hash &&
        ((k = p.key) == key || (key != null && key.equals(k))))
        e = p;
```

`n` 是 table 容量，不是 `size`。空表第一次插入才在这条路径分配；空桶建节点，已有节点时先检查头部，再按后面的树或链表逻辑查找。相等 key 再次 put 通常替换旧值，不是新增一个用户。
### 2. 用一个具体输入走读路径

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/HashMap.java:572-578`

```java
// 导读：引用判断位于 hash 判断之后。即使碰巧仍在同一桶，完整 hash 不同也过不了。
final Node<K,V> getNode(Object key) {
    Node<K,V>[] tab; Node<K,V> first, e; int n, hash; K k;
    if ((tab = table) != null && (n = tab.length) > 0 &&
        (first = tab[(n - 1) & (hash = hash(key))]) != null) {
        if (first.hash == hash && // always check first node
            ((k = first.key) == key || (key != null && key.equals(k))))
            return first;
```

教学示例（Kotlin，假定这个单字段 key 的 hashCode 就是 id）：

```kotlin
data class Key(var id: Int)
val k = Key(1)
val users = HashMap<Key, String>(16)
users[k] = "Ada"           // 节点保存 hash=1，桶 1
k.id = 17                  // 17 & 15 仍是 1；不是换桶才会错
println(users[k])          // 此实现中为 null，节点并没有被删除
```

Java 里 `==` 比对象引用，Kotlin 的 `==` 做 null 安全的结构比较，`===` 才比引用。Java 手写 key 同时维护 `equals` 和 `hashCode`；Kotlin `data class` 默认从主构造属性生成，类体里的显示字段不一定参与。`val` 禁止重新赋值，却不冻结内部可变列表。真正的修复是用不可变业务 ID 作 key，更新对象作 value。上面的代码刻意破坏 Map 的使用前提，不能依赖错误行为跨实现稳定。

## 设计模式与取舍

这里最重要的是 **Map 契约与散列策略**，不是把每次 `if` 叫 Strategy。key 提供相等关系，容器选择桶和冲突结构。换成有序映射还要检查比较器定义的等价关系。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 让 ID 管身份，昵称管展示，别把两种变化绑在一起。 |
| OCP | 增加一种不可变 ID 无须修改 HashMap。 |
| LSP | 换另一种 Map 前确认 null、顺序和等价关系契约。 |
| ISP | 只读调用者只需要 lookup，不必暴露 remove。 |
| DIP | 业务依赖查询接口，不依赖桶数组。 |
| LoD | 调用者不应依靠节点顺序或扩容细节。 |

## 易混点与验证

- **相等与冲突**：相等对象必须同 hash，反向不成立；冲突不会自动覆盖 value。
- **没找到与存了 null**：`get` 都可能返回 null，配合 `containsKey` 判断；它也要重新走查找路径。
- **验证**：运行 [JVM 实验](../labs/README.md)。再把 17 改成 2，对比同桶不同 hash 和不同桶。调试时看 `size`、节点保存的 hash、查询 hash，而不只看 `toString()`。

[闭卷练习 01](../exercises/01-hash-map.md) · [← 开始](../README.md) · [内容目录](../CONTENTS.md) · [33 ConcurrentHashMap 读写：为什么空桶 CAS，非空桶还要锁](33-chm.md) →
