from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import sqlite3
from .anomaly import DEFAULT_FRACTION
from .knowledge import SEEDS

DEFAULT = {
    "provider": "local",
    "model": "",
    "fraction": DEFAULT_FRACTION,
    "retain": True,
    "theme": "graphite",
}


def path():
    return Path(os.environ.get("TRACEFORGE_DB", "data/workspace.sqlite3"))


@contextmanager
def db():
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(p, timeout=5)) as con, con:
        con.row_factory = sqlite3.Row
        yield con


def init():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, created TEXT, title TEXT, total INTEGER, errors INTEGER, data TEXT);
        CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, title TEXT, url TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY, data TEXT);
        """)
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM config").fetchone():
            c.executemany("INSERT INTO docs(title,url,body) VALUES(?,?,?)", SEEDS)
            c.execute("INSERT INTO config VALUES(1,?)", (json.dumps(DEFAULT),))


def settings():
    with db() as c:
        return json.loads(c.execute("SELECT data FROM config WHERE id=1").fetchone()[0])


def docs():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM docs ORDER BY id")]
