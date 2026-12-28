import java.util.HashMap;
import java.util.concurrent.*;

public final class JavaLab {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }

    private static final class Key {
        int id = 1;
        public int hashCode() { return id; }
        public boolean equals(Object other) { return other instanceof Key k && id == k.id; }
    }

    private static void mutableKey() {
        var map = new HashMap<Key, String>(16);
        var k = new Key();
        map.put(k, "Ada");
        k.id = 17;
        check(map.size() == 1 && map.get(k) == null);
        k.id = 1;
        check("Ada".equals(map.get(k)));
        System.out.println("01 OK  同桶不同 hash：节点还在，查询未命中");
    }

    private static void reusedThread() throws Exception {
        var id = ThreadLocal.withInitial(() -> "empty");
        var worker = Executors.newSingleThreadExecutor();
        try {
            worker.submit(() -> id.set("A")).get();
            String leaked = worker.submit(id::get).get();
            worker.submit(id::remove).get();
            String cleared = worker.submit(id::get).get();
            check(leaked.equals("A") && cleared.equals("empty"));
            System.out.println("02 OK  同一 worker 清理前后：" + leaked + " → " + cleared);
        } finally {
            worker.shutdownNow();
        }
    }

    private static void admission() throws Exception {
        var pool = new ThreadPoolExecutor(1, 2, 1, TimeUnit.SECONDS, new ArrayBlockingQueue<>(1));
        var release = new CountDownLatch(1);
        Callable<String> wait = () -> { release.await(); return "done"; };
        try {
            var a = pool.submit(wait);
            var b = pool.submit(wait);
            var c = pool.submit(wait);
            check(pool.getQueue().contains(b) && pool.getPoolSize() == 2);
            try {
                pool.submit(wait);
                throw new AssertionError("D should be rejected");
            } catch (RejectedExecutionException expected) {
                System.out.println("03 OK  A、C 占 worker，B 排队，D 同步拒绝");
            }
            release.countDown();
            a.get(); b.get(); c.get();
            var failed = pool.submit(() -> { throw new IllegalArgumentException("bad input"); });
            try {
                failed.get();
                throw new AssertionError("missing failure");
            } catch (ExecutionException wrapped) {
                check(wrapped.getCause() instanceof IllegalArgumentException);
                System.out.println("03 OK  Future.get → ExecutionException → " + wrapped.getCause());
            }
        } finally {
            release.countDown();
            pool.shutdownNow();
        }
    }

    private static void concurrentUpdates() throws Exception {
        var map = new ConcurrentHashMap<String, Integer>();
        var barrier = new CyclicBarrier(2);
        var pool = Executors.newFixedThreadPool(2);
        try {
            Callable<Void> increment = () -> {
                int old = map.getOrDefault("broken", 0);
                barrier.await(5, TimeUnit.SECONDS); // Force both readers to see zero.
                map.put("broken", old + 1);
                map.merge("atomic", 1, Integer::sum);
                return null;
            };
            var first = pool.submit(increment);
            var second = pool.submit(increment);
            first.get(); second.get();
            check(map.get("broken") == 1 && map.get("atomic") == 2);
            System.out.println("33 OK  ConcurrentHashMap: " + map);
            try {
                map.computeIfAbsent("retry", key -> { throw new IllegalArgumentException(); });
                throw new AssertionError("exception lost");
            } catch (IllegalArgumentException expected) {
                check(!map.containsKey("retry"));
            }
            check(map.computeIfAbsent("retry", key -> 7) == 7);
            check(!map.remove("retry", 6));
            System.out.println("34 OK  失败未占位，重新计算成功，旧版本清理被拒");
        } finally {
            pool.shutdownNow();
        }
    }

    public static void main(String[] args) throws Exception {
        mutableKey();
        reusedThread();
        admission();
        concurrentUpdates();
    }
}
