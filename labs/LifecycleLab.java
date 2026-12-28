import androidx.arch.core.executor.ArchTaskExecutor;
import androidx.arch.core.executor.TaskExecutor;
import androidx.lifecycle.Lifecycle;
import androidx.lifecycle.LifecycleEventObserver;
import androidx.lifecycle.LifecycleOwner;
import androidx.lifecycle.LifecycleRegistry;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.Observer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

/** Real AndroidX dispatch logic with a manual single-thread queue, not an Android Looper. */
public final class LifecycleLab implements LifecycleOwner {
    private final LifecycleRegistry registry = new LifecycleRegistry(this);
    public Lifecycle getLifecycle() { return registry; }

    private static void expect(List<String> events, String... expected) {
        if (!events.equals(List.of(expected))) throw new AssertionError(events);
        System.out.println(events);
    }

    private void nestedRegistration() {
        var events = new ArrayList<String>();
        LifecycleEventObserver b = (owner, event) -> events.add("B:" + event);
        registry.addObserver((LifecycleEventObserver) (owner, event) -> {
            events.add("A:" + event);
            if (event == Lifecycle.Event.ON_START) {
                registry.addObserver(b);
                events.add("A:returned");
            }
        });
        registry.handleLifecycleEvent(Lifecycle.Event.ON_CREATE);
        registry.handleLifecycleEvent(Lifecycle.Event.ON_START);
        registry.handleLifecycleEvent(Lifecycle.Event.ON_STOP);
        expect(events, "A:ON_CREATE", "A:ON_START", "B:ON_CREATE", "A:returned",
                "B:ON_START", "B:ON_STOP", "A:ON_STOP");
        registry.handleLifecycleEvent(Lifecycle.Event.ON_DESTROY);
    }

    private static void nestedUpdate(boolean writerFirst) {
        var data = new MutableLiveData<String>();
        var events = new ArrayList<String>();
        Observer<String> writer = value -> {
            events.add("O1:" + value);
            if (value.equals("A")) data.setValue("B");
        };
        Observer<String> reader = value -> events.add("O2:" + value);
        data.observeForever(writerFirst ? writer : reader);
        data.observeForever(writerFirst ? reader : writer);
        data.setValue("A");
        if (writerFirst) expect(events, "O1:A", "O1:B", "O2:B");
        else expect(events, "O2:A", "O1:A", "O2:B", "O1:B");
        data.removeObserver(writer);
        data.removeObserver(reader);
    }

    public static void main(String[] args) {
        var main = Thread.currentThread();
        var queue = new ArrayDeque<Runnable>();
        var executor = ArchTaskExecutor.getInstance();
        executor.setDelegate(new TaskExecutor() {
            public void executeOnDiskIO(Runnable r) { throw new AssertionError("Unexpected IO"); }
            public void postToMainThread(Runnable r) { queue.add(r); }
            public boolean isMainThread() { return Thread.currentThread() == main; }
        });
        try {
            new LifecycleLab().nestedRegistration();
            System.out.println("19 OK  嵌套注册的追赶与反向通知");
            nestedUpdate(true);
            nestedUpdate(false);
            var data = new MutableLiveData<String>();
            var seen = new ArrayList<String>();
            Observer<String> observer = seen::add;
            data.observeForever(observer);
            data.postValue("A");
            data.postValue("B");
            data.setValue("C");
            if (queue.size() != 1) throw new AssertionError("Expected one post");
            queue.remove().run();
            expect(seen, "C", "B");
            data.removeObserver(observer);
            System.out.println("21 OK  重入分发与待发槽是两种独立机制");
        } finally {
            executor.setDelegate(null);
        }
    }
}
