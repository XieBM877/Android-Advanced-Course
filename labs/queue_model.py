"""A deterministic teaching model, not Android source or a memory-model proof."""

import heapq
import itertools


def delivery():
    # The stack holds (deadline, sequence, name, asynchronous).
    stack = [(120, 1, 'A', False), (105, 2, 'B', False), (105, 3, 'C', False),
             (109, 4, 'barrier', False), (130, 5, 'D', True), (80, 6, 'cancelled', False),
             (0, -1, 'front1', False), (0, -2, 'front2', False)]
    sync, asynchronous = [], []
    while stack:
        when, seq, label, async_flag = stack.pop()
        if label != 'cancelled':
            heapq.heappush(asynchronous if async_flag else sync, (when, seq, label))

    def next_at(now):
        available = [q for q in (sync, asynchronous) if q and q[0][2] != 'barrier']
        if not available:
            return None
        chosen = min(available, key=lambda q: q[0])
        return heapq.heappop(chosen)[2] if chosen[0][0] <= now else None

    assert [next_at(120) for _ in range(5)] == ['front2', 'front1', 'B', 'C', None]
    assert next_at(130) == 'D' and heapq.heappop(sync)[2] == 'barrier'
    assert next_at(130) == 'A'
    print('40 OK  队首逆序、同刻普通消息有序、屏障允许异步，撤屏障后可取 A')


def interleavings(versioned):
    # One consumer (observe, scan, commit) and one producer (push, atomic update).
    failures = []
    for pair in itertools.combinations(range(5), 2):
        reader, writer = iter(('observe', 'scan', 'commit')), iter(('push', 'update'))
        steps = [next(writer if i in pair else reader) for i in range(5)]
        version, deadline = 0, None
        published = notified = retry = False
        for step in steps:
            if step == 'observe':
                snapshot = version
            elif step == 'scan':
                candidate = 120 if published else 300
            elif step == 'commit':
                if version != snapshot:
                    retry = True
                else:
                    deadline = candidate
            elif step == 'push':
                published = True
            elif deadline is None:
                version += int(versioned)
            elif deadline > 120:
                notified = True
        if not (retry or notified or deadline == 120):
            failures.append(steps)
    return failures


if __name__ == '__main__':
    delivery()
    broken = interleavings(False)
    assert broken == [['observe', 'scan', 'push', 'update', 'commit']]
    assert not interleavings(True)
    print('41 OK  10 种交错：布尔模型漏 1 种，版本模型漏 0 种；反例', broken[0])
