"""Replay a deterministic late response and an interrupted SQLite write, offline."""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def commit_page(db, epoch, revision, cursor, title, fail=False):
    with db:
        changed = db.execute('''UPDATE feed_head SET accepted_rev=?, cursor=?
            WHERE account='u' AND partition_key='items' AND session_epoch=?
              AND requested_rev=? AND accepted_rev < ?''',
            (revision, cursor, epoch, revision, revision)).rowcount
        if changed != 1:
            return False
        if fail:
            raise RuntimeError('interrupted before content')
        db.execute('UPDATE items SET title=? WHERE id=1', (title,))
        db.execute('INSERT INTO outbox VALUES (?, ?)', (f'{epoch}:{revision}', title))
    return True


def append_page(db, epoch, revision, expected, following, item_id):
    # One partition in this fixture. Use SQLite IS to allow a null initial cursor.
    with db:
        accepted = db.execute('''UPDATE feed_head SET cursor=?
            WHERE account='u' AND partition_key='items' AND session_epoch=?
              AND requested_rev=? AND accepted_rev=? AND cursor IS ?''',
            (following, epoch, revision, revision, expected)).rowcount
        if accepted != 1:
            return False
        db.execute('INSERT INTO items VALUES (?, ?)', (item_id, f'item-{item_id}'))
    return True


def accept_once(server, operation, title):
    if server.setdefault(operation, title) != title:
        raise ValueError('operation ID reused with different content')


def replay(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE feed_head(account, partition_key, session_epoch, requested_rev,
                                   accepted_rev, cursor, PRIMARY KEY(account, partition_key));
            INSERT INTO feed_head VALUES ('u', 'items', 5, 43, 40, 'old');
            CREATE TABLE items(id PRIMARY KEY, title);
            INSERT INTO items VALUES (1, 'old');
            CREATE TABLE outbox(operation_id PRIMARY KEY, title);
        ''')
        try:
            commit_page(db, 5, 43, 'C2', 'A43', fail=True)
        except RuntimeError:
            pass
        assert db.execute('SELECT cursor, title FROM feed_head, items').fetchone() == ('old', 'old')
        assert not commit_page(db, 4, 43, 'bad', 'old session')
        assert commit_page(db, 5, 43, 'C2', 'A43')
        for revision in (42, 41, 43):
            assert not commit_page(db, 5, revision, 'bad', 'stale or replayed')
    # Independent fake server. The first successful request loses its local acknowledgement.
    server = {}
    for lose_ack in (True, False):
        with closing(sqlite3.connect(path)) as db, db:
            assert db.execute('SELECT cursor, title FROM feed_head, items').fetchone() == ('C2', 'A43')
            operation, title = db.execute('SELECT * FROM outbox').fetchone()
            accept_once(server, operation, title)
            if not lose_ack:
                db.execute('DELETE FROM outbox WHERE operation_id=?', (operation,))
    with closing(sqlite3.connect(path)) as db:
        assert not db.execute('SELECT * FROM outbox').fetchall()
        assert append_page(db, 5, 43, 'C2', 'C3', 2)
        assert not append_page(db, 5, 43, 'C2', 'late', 3)
        assert not append_page(db, 4, 43, 'C3', 'old-session', 4)
        assert not append_page(db, 5, 42, 'C3', 'stale', 5)
        assert db.execute('SELECT cursor FROM feed_head').fetchone() == ('C3',)
        assert db.execute('SELECT id FROM items ORDER BY id').fetchall() == [(1,), (2,)]
    try:
        accept_once(server, '5:43', 'different content')
    except ValueError:
        pass
    else:
        raise AssertionError('server should reject an idempotency conflict')
    assert server == {'5:43': 'A43'}
    print('57/64 OK  回滚、会话与游标校验、重开补扫、幂等确认和同号异载荷冲突')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('此实验依赖 assert，不能使用 -O')
    with tempfile.TemporaryDirectory() as folder:
        replay(Path(folder) / 'feed.sqlite')
