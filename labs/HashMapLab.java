import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;

/** Read-only observations of the local JDK, except for the final independent pointer model. */
public final class HashMapLab {
    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static Object field(Object object, String name) throws ReflectiveOperationException {
        for (Class<?> type = object.getClass(); type != null; type = type.getSuperclass()) {
            try {
                Field f = type.getDeclaredField(name);
                f.setAccessible(true);
                return f.get(object);
            } catch (NoSuchFieldException inherited) {
                // TreeNode inherits hash, key and next from Node.
            }
        }
        throw new NoSuchFieldException(name);
    }

    private static Object[] table(HashMap<?, ?> map) throws ReflectiveOperationException {
        return (Object[]) field(map, "table");
    }

    private static String kind(HashMap<?, ?> map, int index) throws ReflectiveOperationException {
        return table(map)[index].getClass().getSimpleName();
    }

    private static List<Integer> bucket(HashMap<Integer, ?> map, int index) throws ReflectiveOperationException {
        var keys = new ArrayList<Integer>();
        for (Object p = table(map)[index]; p != null; p = field(p, "next")) {
            check(keys.size() < map.size(), "unexpected next cycle");
            keys.add((Integer) field(p, "key"));
        }
        return keys;
    }

    private static final class Key {
        int id;
        Key(int id) { this.id = id; }
        public int hashCode() { return id; }
        public boolean equals(Object other) { return other instanceof Key k && id == k.id; }
    }

    private static void changedKey() throws ReflectiveOperationException {
        var map = new HashMap<Key, String>(16);
        var k = new Key(1);
        map.put(k, "Ada");
        Object node = table(map)[1];
        for (int id : new int[] {1, 2, 17, 1}) {
            k.id = id;
            int h = id ^ (id >>> 16);
            int index = h & (table(map).length - 1);
            System.out.printf("id=%d  bucket=%d  node.hash=%s  sameKey=%s  get=%s  size=%d%n",
                    id, index, field(node, "hash"), field(node, "key") == k, map.get(k), map.size());
            check(field(node, "key") == k && field(node, "hash").equals(1), "stored key and hash");
            check(map.size() == 1 && map.containsKey(k) == (id == 1), "lookup after mutation");
            check(id == 1 ? "Ada".equals(map.get(k)) : map.get(k) == null, "unexpected value");
        }
        k.id = 17;
        check(map.get(new Key(1)) == null && map.get(new Key(17)) == null, "new lookup keys");
        check(map.remove(k) == null && map.size() == 1 && map.keySet().iterator().next() == k,
                "iteration still sees the stale entry");
        map.put(k, "new");
        check(map.size() == 2 && map.keySet().stream().allMatch(key -> key == k), "duplicate reference");
        check("new".equals(map.remove(k)) && map.size() == 1 && map.get(k) == null, "stale node remains");
        System.out.println("01-A OK  同一个引用被插入两次；删除新节点后，旧节点仍占一个位置");
    }

    private static void collisionsAndResize() throws ReflectiveOperationException {
        var words = new HashMap<String, Integer>();
        check("Aa".hashCode() == "BB".hashCode() && !"Aa".equals("BB"), "collision fixture");
        words.put("Aa", 1);
        words.put("BB", 2);
        check(words.put(new String("Aa"), 3) == 1 && words.size() == 2 && words.get("BB") == 2,
                "collision is not equality");
        var map = new HashMap<Integer, Integer>();
        check(table(map) == null, "lazy table");
        for (int k : new int[] {1, 17, 33, 49}) map.put(k, k);
        for (int k = 2; k <= 9; k++) map.put(k, k);
        map.put(1, -1);
        check(map.size() == 12 && table(map).length == 16 && field(map, "threshold").equals(12), "threshold");
        check(bucket(map, 1).equals(List.of(1, 17, 33, 49)), "before resize");
        map.put(10, 10);
        check(table(map).length == 32 && field(map, "threshold").equals(24), "resize");
        check(bucket(map, 1).equals(List.of(1, 33)) && bucket(map, 17).equals(List.of(17, 49)), "split");
        System.out.printf("01-B OK  16 → 32：桶 1=%s，桶 17=%s%n", bucket(map, 1), bucket(map, 17));
    }

    private static HashMap<Integer, Integer> colliders(int capacity, int count) {
        var map = new HashMap<Integer, Integer>(capacity);
        for (int i = 0; i < count; i++) map.put(1 + 64 * i, i);
        return map;
    }

    private static void trees() throws ReflectiveOperationException {
        var map = colliders(16, 7);
        int[] capacities = {16, 32, 64, 64};
        for (int i = 7; i <= 10; i++) {
            map.put(1 + 64 * i, i);
            System.out.printf("put #%d  capacity=%d  bin=%s%n", i + 1, table(map).length, kind(map, 1));
            check(table(map).length == capacities[i - 7], "collision resize");
            check(kind(map, 1).equals(i == 10 ? "TreeNode" : "Node"), "treeification");
        }
        var preSized = colliders(64, 8);
        check(kind(preSized, 1).equals("Node"), "8-node list");
        preSized.put(513, 8);
        check(kind(preSized, 1).equals("TreeNode"), "9-node tree");
        var computed = colliders(64, 7);
        computed.computeIfAbsent(449, ignored -> 7);
        check(computed.size() == 8 && kind(computed, 1).equals("TreeNode"), "computeIfAbsent path");
        System.out.println("容量 64：普通 put 第 9 个变树；7 个旧节点后 computeIfAbsent 第 8 个变树");
        var split = colliders(64, 13);
        for (int k = 2; k <= 36; k++) split.put(k, k);
        check(table(split).length == 64 && split.size() == 48 && bucket(split, 1).size() == 13, "before split");
        split.put(37, 37);
        check(table(split).length == 128 && split.size() == 49, "split threshold");
        check(bucket(split, 1).size() == 7 && kind(split, 1).equals("TreeNode"), "7 remain in tree");
        check(bucket(split, 65).size() == 6 && kind(split, 65).equals("Node"), "6 become list");
        for (int i = 0; i < 13; i++) check(split.get(1 + i * 64) == i, "lost mapping");
        System.out.println("01-C OK  64 → 128：桶 1 留 7 个 TreeNode，桶 65 退回 6 个 Node");
        for (boolean ascending : new boolean[] {true, false}) {
            var tree = colliders(64, 9);
            for (int i = 0; i < 8; i++) {
                tree.remove(1 + (ascending ? i : 8 - i) * 64);
                if (kind(tree, 1).equals("Node")) {
                    System.out.printf("普通 remove：%s删除，第一次变回链表时剩 %d 个节点%n",
                            ascending ? "升序" : "降序", tree.size());
                    break; // Observe this JVM, not a universal numeric threshold.
                }
            }
        }
    }

    private static final class Link {
        final String name;
        Link next;
        Link(String name) { this.name = name; }
    }

    // One destination bucket per worker, but the old Entry objects are shared.
    private static final class Transfer {
        Link current, saved, head;
        Transfer(Link oldHead) { current = oldHead; }
        void readNext() { saved = current.next; }
        void prepend() {
            current.next = head;
            head = current;
            current = saved;
        }
        void step() { readNext(); prepend(); }
    }

    private static void oldTransferModel() {
        var a = new Link("A");
        var b = new Link("B");
        a.next = b;
        var t1 = new Transfer(a);
        var t2 = new Transfer(a);
        t1.readNext();                    // Pause T1 after saving B.
        t2.step(); t2.step();             // T2: B → A → null.
        check(t2.head == b && b.next == a && a.next == null, "T2 reversal");
        t1.prepend();                     // Resume using the old saved pointer.
        t1.step();                        // B.next now points to A, so A is revisited.
        check(t1.current == a, "revisit A");
        t1.step();
        check(t1.current == null && t1.head == a && a.next == b && b.next == a, "cycle");
        Link p = t1.head;
        var visited = new ArrayList<String>();
        for (int i = 0; i < 6; i++, p = p.next) visited.add(p.name);
        System.out.println("01-D OK  7u 头插迁移模型，查找不存在的键，限走六步：" + visited);
    }

    public static void main(String[] args) throws ReflectiveOperationException {
        System.out.println("本机 JDK " + Runtime.version() + "，非 Android 或历史 JDK 实机");
        changedKey();
        collisionsAndResize();
        trees();
        oldTransferModel();
    }
}
