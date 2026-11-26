"""Banco de dados SQLite do projeto: conexão segura, transações e esquema."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS nodes (
    id             INTEGER PRIMARY KEY,
    parent_id      INTEGER REFERENCES nodes(id) ON DELETE CASCADE,
    section        TEXT NOT NULL DEFAULT 'manuscript',
    kind           TEXT NOT NULL,
    title          TEXT NOT NULL DEFAULT '',
    position       REAL NOT NULL DEFAULT 0,
    content        TEXT NOT NULL DEFAULT '',
    plain          TEXT NOT NULL DEFAULT '',
    synopsis       TEXT NOT NULL DEFAULT '',
    notes          TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT '',
    label_color    TEXT NOT NULL DEFAULT '',
    word_count     INTEGER NOT NULL DEFAULT 0,
    char_count     INTEGER NOT NULL DEFAULT 0,
    word_goal      INTEGER NOT NULL DEFAULT 0,
    include_export INTEGER NOT NULL DEFAULT 1,
    props          TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    trashed_at     TEXT
);
CREATE INDEX IF NOT EXISTS idx_nodes_parent ON nodes(parent_id, position);

CREATE TABLE IF NOT EXISTS revisions (
    id          INTEGER PRIMARY KEY,
    target_type TEXT NOT NULL,
    target_id   INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    title       TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL,
    word_count  INTEGER NOT NULL DEFAULT 0,
    reason      TEXT NOT NULL DEFAULT 'auto'
);
CREATE INDEX IF NOT EXISTS idx_revisions_target ON revisions(target_type, target_id, created_at);

CREATE TABLE IF NOT EXISTS media (
    id          INTEGER PRIMARY KEY,
    sha256      TEXT NOT NULL UNIQUE,
    filename    TEXT NOT NULL,
    ext         TEXT NOT NULL,
    kind        TEXT NOT NULL,
    size        INTEGER NOT NULL DEFAULT 0,
    width       INTEGER,
    height      INTEGER,
    rel_path    TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    trashed_at  TEXT
);

CREATE TABLE IF NOT EXISTS media_links (
    id          INTEGER PRIMARY KEY,
    media_id    INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL,
    target_id   INTEGER NOT NULL,
    position    REAL NOT NULL DEFAULT 0,
    UNIQUE (media_id, target_type, target_id)
);
CREATE INDEX IF NOT EXISTS idx_media_links_target ON media_links(target_type, target_id);

CREATE TABLE IF NOT EXISTS categories (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    icon       TEXT NOT NULL DEFAULT 'folder',
    color      TEXT NOT NULL DEFAULT '',
    position   REAL NOT NULL DEFAULT 0,
    builtin    TEXT,
    fields     TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    trashed_at TEXT
);

CREATE TABLE IF NOT EXISTS entries (
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    aliases     TEXT NOT NULL DEFAULT '',
    summary     TEXT NOT NULL DEFAULT '',
    fields      TEXT NOT NULL DEFAULT '{}',
    content     TEXT NOT NULL DEFAULT '',
    plain       TEXT NOT NULL DEFAULT '',
    image_id    INTEGER REFERENCES media(id) ON DELETE SET NULL,
    tags        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    trashed_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_entries_category ON entries(category_id, name);

CREATE TABLE IF NOT EXISTS relations (
    id         INTEGER PRIMARY KEY,
    src_type   TEXT NOT NULL,
    src_id     INTEGER NOT NULL,
    label      TEXT NOT NULL DEFAULT '',
    dst_type   TEXT NOT NULL,
    dst_id     INTEGER NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_relations_src ON relations(src_type, src_id);
CREATE INDEX IF NOT EXISTS idx_relations_dst ON relations(dst_type, dst_id);

CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY,
    parent_id  INTEGER REFERENCES notes(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL DEFAULT 'note',
    note_type  TEXT NOT NULL DEFAULT 'anotacao',
    title      TEXT NOT NULL DEFAULT '',
    content    TEXT NOT NULL DEFAULT '',
    plain      TEXT NOT NULL DEFAULT '',
    pinned     INTEGER NOT NULL DEFAULT 0,
    color      TEXT NOT NULL DEFAULT '',
    position   REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    trashed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notes_parent ON notes(parent_id, position);

CREATE TABLE IF NOT EXISTS timelines (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    color       TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    position    REAL NOT NULL DEFAULT 0,
    visible     INTEGER NOT NULL DEFAULT 1,
    book_id     INTEGER REFERENCES nodes(id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL,
    trashed_at  TEXT
);

CREATE TABLE IF NOT EXISTS eras (
    id          INTEGER PRIMARY KEY,
    timeline_id INTEGER REFERENCES timelines(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    start_year  INTEGER NOT NULL,
    end_year    INTEGER,
    color       TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY,
    timeline_id INTEGER NOT NULL REFERENCES timelines(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    year        INTEGER NOT NULL DEFAULT 0,
    month       INTEGER,
    day         INTEGER,
    date_label  TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT '',
    color       TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    position    REAL NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    trashed_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_timeline ON events(timeline_id, year, month, day);

CREATE TABLE IF NOT EXISTS search_index (
    kind    TEXT NOT NULL,
    ref_id  INTEGER NOT NULL,
    title   TEXT NOT NULL,
    title_f TEXT NOT NULL,
    body    TEXT NOT NULL,
    body_f  TEXT NOT NULL,
    PRIMARY KEY (kind, ref_id)
);

CREATE TABLE IF NOT EXISTS writing_log (
    day   TEXT PRIMARY KEY,
    words INTEGER NOT NULL DEFAULT 0
);
"""


class DatabaseError(Exception):
    pass


class Database:
    """Conexão única com o arquivo do projeto.

    Usa WAL + synchronous=FULL: cada gravação confirmada sobrevive a quedas de energia,
    e o banco nunca fica num estado intermediário.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._depth = 0
        try:
            self.conn = sqlite3.connect(str(self.path), isolation_level=None, timeout=10)
        except sqlite3.Error as exc:  # pragma: no cover - depende do disco
            raise DatabaseError(f"Não foi possível abrir o banco: {exc}") from exc
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA busy_timeout = 8000")
        mode = self.conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if str(mode).lower() != "wal":  # sistemas de arquivos sem suporte (raro)
            self.conn.execute("PRAGMA journal_mode = DELETE")
        self.conn.execute("PRAGMA synchronous = FULL")
        self.conn.execute("PRAGMA temp_store = MEMORY")

    # ---- consultas ----------------------------------------------------------
    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        return self.conn.execute(sql, tuple(params))

    def executemany(self, sql: str, seq: Iterable[Iterable[Any]]) -> sqlite3.Cursor:
        return self.conn.executemany(sql, seq)

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, tuple(params)).fetchall()

    def one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, tuple(params)).fetchone()

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = None) -> Any:
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return default if row is None or row[0] is None else row[0]

    def insert(self, table: str, values: dict[str, Any]) -> int:
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        cur = self.conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))
        return int(cur.lastrowid)

    def update(self, table: str, row_id: int, values: dict[str, Any]) -> None:
        if not values:
            return
        sets = ", ".join(f"{k} = ?" for k in values)
        self.conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*values.values(), row_id))

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Transação aninhável (savepoints). Tudo ou nada."""
        name = f"sp{self._depth}"
        if self._depth == 0:
            self.conn.execute("BEGIN IMMEDIATE")
        else:
            self.conn.execute(f"SAVEPOINT {name}")
        self._depth += 1
        try:
            yield
        except BaseException:
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("ROLLBACK")
            else:
                self.conn.execute(f"ROLLBACK TO {name}")
                self.conn.execute(f"RELEASE {name}")
            raise
        else:
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("COMMIT")
            else:
                self.conn.execute(f"RELEASE {name}")

    # ---- esquema ------------------------------------------------------------
    def user_version(self) -> int:
        return int(self.scalar("PRAGMA user_version", default=0))

    def migrate(self) -> None:
        version = self.user_version()
        if version > SCHEMA_VERSION:
            raise DatabaseError(
                "Este projeto foi criado por uma versão mais nova do NÓRIA. Atualize o programa para abri-lo."
            )
        if version < 1:
            # executescript faz COMMIT implícito; por isso a transação vai dentro do script
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA + f"PRAGMA user_version = {SCHEMA_VERSION};COMMIT;")
        # migrações futuras: if version < 2: ...

    def quick_check(self) -> list[str]:
        rows = self.query("PRAGMA integrity_check")
        msgs = [str(r[0]) for r in rows]
        return [] if msgs == ["ok"] else msgs

    def foreign_key_problems(self) -> list[sqlite3.Row]:
        return self.query("PRAGMA foreign_key_check")

    def backup_to(self, dest: Path) -> None:
        """Cópia consistente do banco (mesmo com o projeto aberto)."""
        target = sqlite3.connect(str(dest))
        try:
            self.conn.backup(target)
        finally:
            target.close()

    def checkpoint(self) -> None:
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass

    def close(self) -> None:
        try:
            self.checkpoint()
            self.conn.close()
        except sqlite3.Error:
            pass
