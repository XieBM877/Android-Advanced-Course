"""Linux + Python >= 3.10: observe ordinary eventfd readiness and aggregation."""

import os
import select
import threading


def main():
    if not hasattr(os, 'eventfd') or not hasattr(select, 'epoll'):
        print('39 SKIP  需要 Linux 的 eventfd 和 epoll，当前平台不支持。')
        return
    fd = os.eventfd(0, os.EFD_NONBLOCK | os.EFD_CLOEXEC)
    try:
        with select.epoll() as ep:
            ep.register(fd, select.EPOLLIN)
            for _ in range(4):
                os.eventfd_write(fd, 1)
            assert ep.poll(0) == [(fd, select.EPOLLIN)]
            assert os.eventfd_read(fd) == 4 and not ep.poll(0)
            # The writer may run before or after the reader enters the syscall.
            writer = threading.Thread(target=os.eventfd_write, args=(fd, 1))
            writer.start()
            ready = ep.poll(3)
            writer.join()
            assert ready == [(fd, select.EPOLLIN)] and os.eventfd_read(fd) == 1
            print('39 OK  先写后等、计数合并、消费后清空、跨线程通知')
    finally:
        os.close(fd)


if __name__ == '__main__':
    main()
