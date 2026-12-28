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
            assert server.setdefault(operation, title) == title
            if not lose_ack:
                db.execute('DELETE FROM outbox WHERE operation_id=?', (operation,))
    with closing(sqlite3.connect(path)) as db:
        assert not db.execute('SELECT * FROM outbox').fetchall()
    assert server == {'5:43': 'A43'}
    print('64 OK  SQLite 回滚、会话隔离、乱序与重复响应、关闭重开后补扫、幂等确认')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        replay(Path(folder) / 'feed.sqlite')
