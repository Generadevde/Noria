"""Banco da comunidade: projeção pública das obras + leitores, leitura, comentários, memória e fila de geração.

É o ``PublicCorpusRepository`` do documento: a única fonte de texto que a simulação enxerga são as tabelas
``public_*`` deste arquivo, preenchidas pela projeção. Não existe caminho daqui para o banco privado.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 7

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

-- projeção pública (somente material autorizado) ----------------------------------------
CREATE TABLE IF NOT EXISTS projects_public (
    uid TEXT PRIMARY KEY, name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ativo', joined_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS works_public (
    uid TEXT PRIMARY KEY, project_uid TEXT NOT NULL REFERENCES projects_public(uid), title TEXT NOT NULL,
    synopsis TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS publications (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid), kind TEXT NOT NULL,
    title TEXT NOT NULL, ordinal REAL NOT NULL, status TEXT NOT NULL, author_note TEXT NOT NULL DEFAULT '',
    current_version TEXT, first_sim REAL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_publications_work ON publications(work_uid, ordinal);
CREATE TABLE IF NOT EXISTS publication_versions (
    uid TEXT PRIMARY KEY, publication_uid TEXT NOT NULL REFERENCES publications(uid), number INTEGER NOT NULL,
    change TEXT NOT NULL, title TEXT NOT NULL, content_hash TEXT NOT NULL, words INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, sim_time REAL NOT NULL,
    UNIQUE (publication_uid, number)
);
CREATE TABLE IF NOT EXISTS public_blocks (
    version_uid TEXT NOT NULL REFERENCES publication_versions(uid), position INTEGER NOT NULL, uid TEXT NOT NULL,
    kind TEXT NOT NULL, html TEXT NOT NULL, text TEXT NOT NULL, hash TEXT NOT NULL, offset INTEGER NOT NULL,
    PRIMARY KEY (version_uid, position)
);
CREATE INDEX IF NOT EXISTS idx_public_blocks_uid ON public_blocks(uid);
CREATE TABLE IF NOT EXISTS projection_log (key TEXT PRIMARY KEY, applied_at TEXT NOT NULL);

-- simulação ---------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clock (
    id INTEGER PRIMARY KEY CHECK (id = 1), sim_time REAL NOT NULL, seed INTEGER NOT NULL,
    paused INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS readers (
    uid TEXT PRIMARY KEY, handle TEXT NOT NULL UNIQUE, name TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '',
    avatar INTEGER NOT NULL DEFAULT 0, joined_sim REAL NOT NULL, tier TEXT NOT NULL, archetypes TEXT NOT NULL,
    traits TEXT NOT NULL, style TEXT NOT NULL, prefs TEXT NOT NULL DEFAULT '{}', active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_readers_tier ON readers(tier, active);
CREATE TABLE IF NOT EXISTS reader_progress (
    reader_uid TEXT NOT NULL REFERENCES readers(uid), publication_uid TEXT NOT NULL REFERENCES publications(uid),
    version_uid TEXT NOT NULL REFERENCES publication_versions(uid), status TEXT NOT NULL,
    read_upto INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL, started_sim REAL NOT NULL,
    updated_sim REAL NOT NULL, finished_sim REAL,
    PRIMARY KEY (reader_uid, publication_uid)
);
CREATE INDEX IF NOT EXISTS idx_progress_pub ON reader_progress(publication_uid, status);
CREATE TABLE IF NOT EXISTS indirect_exposures (
    id INTEGER PRIMARY KEY, reader_uid TEXT NOT NULL, version_uid TEXT NOT NULL, block_uid TEXT NOT NULL,
    via_comment TEXT NOT NULL, confidence REAL NOT NULL, sim_time REAL NOT NULL,
    UNIQUE (reader_uid, block_uid, via_comment)
);
CREATE TABLE IF NOT EXISTS comments (
    uid TEXT PRIMARY KEY, author_kind TEXT NOT NULL, reader_uid TEXT REFERENCES readers(uid),
    publication_uid TEXT NOT NULL REFERENCES publications(uid),
    version_uid TEXT NOT NULL REFERENCES publication_versions(uid), parent_uid TEXT REFERENCES comments(uid),
    anchor_block TEXT, anchor_start INTEGER, anchor_end INTEGER, anchor_excerpt TEXT, anchor_hash TEXT,
    body TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'comentario', evidence TEXT NOT NULL DEFAULT '[]',
    sim_time REAL NOT NULL, created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'visivel',
    generator TEXT NOT NULL, model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_pub ON comments(publication_uid, sim_time);
CREATE INDEX IF NOT EXISTS idx_comments_block ON comments(anchor_block);
CREATE TABLE IF NOT EXISTS reactions (
    id INTEGER PRIMARY KEY, target_uid TEXT NOT NULL, reader_uid TEXT NOT NULL, kind TEXT NOT NULL,
    sim_time REAL NOT NULL, generator TEXT NOT NULL DEFAULT 'procedural',
    UNIQUE (target_uid, reader_uid, kind)
);
CREATE INDEX IF NOT EXISTS idx_reactions_target ON reactions(target_uid);
CREATE TABLE IF NOT EXISTS reader_memories (
    id INTEGER PRIMARY KEY, reader_uid TEXT NOT NULL REFERENCES readers(uid), kind TEXT NOT NULL,
    text TEXT NOT NULL, publication_uid TEXT, version_uid TEXT, source_uid TEXT, importance REAL NOT NULL,
    sim_time REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_reader ON reader_memories(reader_uid, sim_time);
CREATE TABLE IF NOT EXISTS social_edges (
    a_uid TEXT NOT NULL, b_uid TEXT NOT NULL, kind TEXT NOT NULL, weight REAL NOT NULL, updated_sim REAL NOT NULL,
    PRIMARY KEY (a_uid, b_uid, kind)
);
CREATE TABLE IF NOT EXISTS generation_jobs (
    uid TEXT PRIMARY KEY, key TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, reader_uid TEXT NOT NULL,
    publication_uid TEXT NOT NULL, version_uid TEXT NOT NULL, parent_uid TEXT, due_sim REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente', attempts INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON generation_jobs(status, due_sim);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY, sim_time REAL NOT NULL, kind TEXT NOT NULL, reader_uid TEXT, target_uid TEXT,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_activity_time ON activity_log(sim_time);
"""


# versão 2: fórum e petições (anexo de expansão comunitária)
SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS threads (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'conversa', author_kind TEXT NOT NULL, reader_uid TEXT REFERENCES readers(uid),
    status TEXT NOT NULL DEFAULT 'aberto', origin_kind TEXT NOT NULL DEFAULT '', origin_uid TEXT,
    created_sim REAL NOT NULL, last_sim REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_threads_work ON threads(work_uid, last_sim);
CREATE TABLE IF NOT EXISTS posts (
    uid TEXT PRIMARY KEY, thread_uid TEXT NOT NULL REFERENCES threads(uid), author_kind TEXT NOT NULL,
    reader_uid TEXT REFERENCES readers(uid), parent_uid TEXT REFERENCES posts(uid), body TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'post', evidence TEXT NOT NULL DEFAULT '[]', sim_time REAL NOT NULL,
    created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'visivel', generator TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_thread ON posts(thread_uid, sim_time);
CREATE TABLE IF NOT EXISTS petitions (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), creator_kind TEXT NOT NULL,
    creator_uid TEXT REFERENCES readers(uid), title TEXT NOT NULL, request TEXT NOT NULL,
    justification TEXT NOT NULL DEFAULT '', category TEXT NOT NULL, goal INTEGER, status TEXT NOT NULL,
    author_position TEXT NOT NULL DEFAULT 'sem_resposta', revision INTEGER NOT NULL DEFAULT 1,
    origin_kind TEXT NOT NULL DEFAULT '', origin_uid TEXT, thread_uid TEXT REFERENCES threads(uid),
    evidence TEXT NOT NULL DEFAULT '[]', created_sim REAL NOT NULL, deadline_sim REAL, updated_sim REAL NOT NULL,
    created_at TEXT NOT NULL, generator TEXT NOT NULL DEFAULT 'autor', model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE INDEX IF NOT EXISTS idx_petitions_work ON petitions(work_uid, status);
CREATE TABLE IF NOT EXISTS petition_revisions (
    id INTEGER PRIMARY KEY, petition_uid TEXT NOT NULL REFERENCES petitions(uid), revision INTEGER NOT NULL,
    title TEXT NOT NULL, request TEXT NOT NULL, justification TEXT NOT NULL, goal INTEGER,
    substantial INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '', sim_time REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS petition_signatures (
    id INTEGER PRIMARY KEY, petition_uid TEXT NOT NULL REFERENCES petitions(uid), revision INTEGER NOT NULL,
    reader_uid TEXT NOT NULL REFERENCES readers(uid), signed_sim REAL NOT NULL, discovered_via TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '', withdrawn_sim REAL,
    UNIQUE (petition_uid, revision, reader_uid)
);
CREATE INDEX IF NOT EXISTS idx_signatures_pet ON petition_signatures(petition_uid, revision);
CREATE TABLE IF NOT EXISTS petition_responses (
    id INTEGER PRIMARY KEY, petition_uid TEXT NOT NULL REFERENCES petitions(uid), position TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '', public INTEGER NOT NULL DEFAULT 1, sim_time REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS petition_links (
    id INTEGER PRIMARY KEY, a_uid TEXT NOT NULL, b_uid TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (a_uid, b_uid, kind)
);
"""


# versão 3: teorias, cápsulas do tempo e enquetes
SCHEMA_V3 = """
CREATE TABLE IF NOT EXISTS theories (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), creator_kind TEXT NOT NULL,
    creator_uid TEXT REFERENCES readers(uid), title TEXT NOT NULL, hypothesis TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'aberta', status_reason TEXT NOT NULL DEFAULT '', status_source TEXT,
    known_versions TEXT NOT NULL DEFAULT '[]', evidence TEXT NOT NULL DEFAULT '[]', confidence INTEGER,
    created_sim REAL NOT NULL, updated_sim REAL NOT NULL, created_at TEXT NOT NULL,
    generator TEXT NOT NULL DEFAULT 'autor', model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE INDEX IF NOT EXISTS idx_theories_work ON theories(work_uid, status);
CREATE TABLE IF NOT EXISTS theory_stances (
    id INTEGER PRIMARY KEY, theory_uid TEXT NOT NULL REFERENCES theories(uid),
    reader_uid TEXT NOT NULL REFERENCES readers(uid), stance TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '[]', sim_time REAL NOT NULL, generator TEXT NOT NULL DEFAULT 'procedural'
);
CREATE INDEX IF NOT EXISTS idx_stances_theory ON theory_stances(theory_uid, reader_uid, sim_time);
CREATE TABLE IF NOT EXISTS theory_status_log (
    id INTEGER PRIMARY KEY, theory_uid TEXT NOT NULL REFERENCES theories(uid), status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '', source TEXT, by_kind TEXT NOT NULL, sim_time REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS time_capsules (
    uid TEXT PRIMARY KEY, key TEXT NOT NULL UNIQUE, title TEXT NOT NULL, reason TEXT NOT NULL,
    corpus TEXT NOT NULL, snapshot TEXT NOT NULL, sim_time REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS polls (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), question TEXT NOT NULL, multiple INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'aberta', creator_kind TEXT NOT NULL DEFAULT 'autor', created_sim REAL NOT NULL,
    closes_sim REAL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS poll_options (
    uid TEXT PRIMARY KEY, poll_uid TEXT NOT NULL REFERENCES polls(uid), position INTEGER NOT NULL, label TEXT NOT NULL,
    theme TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS poll_votes (
    id INTEGER PRIMARY KEY, poll_uid TEXT NOT NULL REFERENCES polls(uid), option_uid TEXT NOT NULL REFERENCES poll_options(uid),
    reader_uid TEXT NOT NULL REFERENCES readers(uid), sim_time REAL NOT NULL,
    UNIQUE (poll_uid, reader_uid, option_uid)
);
"""


# versão 4: entrevistas e fã-clubes
SCHEMA_V4 = """
CREATE TABLE IF NOT EXISTS interviews (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), title TEXT NOT NULL, allowed TEXT NOT NULL DEFAULT '',
    forbidden TEXT NOT NULL DEFAULT '', max_questions INTEGER NOT NULL DEFAULT 5, status TEXT NOT NULL DEFAULT 'aberta',
    thread_uid TEXT REFERENCES threads(uid), created_sim REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interview_questions (
    uid TEXT PRIMARY KEY, interview_uid TEXT NOT NULL REFERENCES interviews(uid),
    reader_uid TEXT NOT NULL REFERENCES readers(uid), text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pendente',
    sim_time REAL NOT NULL, generator TEXT NOT NULL DEFAULT 'modelo', model TEXT NOT NULL DEFAULT '', job_uid TEXT,
    UNIQUE (interview_uid, reader_uid)
);
CREATE TABLE IF NOT EXISTS interview_answers (
    uid TEXT PRIMARY KEY, question_uid TEXT NOT NULL UNIQUE REFERENCES interview_questions(uid), text TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'declaracao', public INTEGER NOT NULL DEFAULT 0, sim_time REAL NOT NULL,
    published_sim REAL
);
CREATE TABLE IF NOT EXISTS groups (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid), name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '', focus TEXT NOT NULL, founder_uid TEXT REFERENCES readers(uid),
    origin_kind TEXT NOT NULL DEFAULT '', origin_uid TEXT, status TEXT NOT NULL DEFAULT 'ativo',
    created_sim REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_members (
    group_uid TEXT NOT NULL REFERENCES groups(uid), reader_uid TEXT NOT NULL REFERENCES readers(uid),
    role TEXT NOT NULL DEFAULT 'membro', joined_sim REAL NOT NULL, left_sim REAL,
    PRIMARY KEY (group_uid, reader_uid)
);
"""


# versão 5: criações de fãs (resenhas, dossiês, fanfics, memes, “E se?”, mistérios), debates e Wiki pública
SCHEMA_V5 = """
CREATE TABLE IF NOT EXISTS fan_works (
    uid TEXT PRIMARY KEY, kind TEXT NOT NULL, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), reader_uid TEXT REFERENCES readers(uid), title TEXT NOT NULL,
    body TEXT NOT NULL, sections TEXT NOT NULL DEFAULT '[]', evidence TEXT NOT NULL DEFAULT '[]', rating INTEGER,
    level INTEGER, resolved_by TEXT, resolved_note TEXT NOT NULL DEFAULT '', highlighted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'visivel', sim_time REAL NOT NULL, created_at TEXT NOT NULL,
    generator TEXT NOT NULL DEFAULT 'modelo', model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE INDEX IF NOT EXISTS idx_fan_works_kind ON fan_works(kind, sim_time);
CREATE TABLE IF NOT EXISTS debates (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid),
    publication_uid TEXT REFERENCES publications(uid), kind TEXT NOT NULL, question TEXT NOT NULL,
    side_a TEXT NOT NULL, side_b TEXT NOT NULL, conditions TEXT NOT NULL DEFAULT '', rounds INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'aberto', creator_kind TEXT NOT NULL DEFAULT 'autor', created_sim REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS debate_arguments (
    uid TEXT PRIMARY KEY, debate_uid TEXT NOT NULL REFERENCES debates(uid), reader_uid TEXT REFERENCES readers(uid),
    author_kind TEXT NOT NULL DEFAULT 'leitor', side TEXT NOT NULL, round INTEGER NOT NULL, body TEXT NOT NULL,
    reply_to TEXT, evidence TEXT NOT NULL DEFAULT '[]', sim_time REAL NOT NULL, generator TEXT NOT NULL DEFAULT 'modelo',
    model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE TABLE IF NOT EXISTS debate_votes (
    id INTEGER PRIMARY KEY, debate_uid TEXT NOT NULL REFERENCES debates(uid), reader_uid TEXT NOT NULL,
    choice TEXT NOT NULL, sim_time REAL NOT NULL, UNIQUE (debate_uid, reader_uid)
);
CREATE TABLE IF NOT EXISTS wiki_pages (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid), title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ativa', created_sim REAL NOT NULL, UNIQUE (work_uid, title)
);
CREATE TABLE IF NOT EXISTS wiki_revisions (
    id INTEGER PRIMARY KEY, page_uid TEXT NOT NULL REFERENCES wiki_pages(uid), reader_uid TEXT,
    author_kind TEXT NOT NULL DEFAULT 'leitor', upto_publication TEXT, claims TEXT NOT NULL, summary TEXT NOT NULL,
    approved INTEGER NOT NULL DEFAULT 0, sim_time REAL NOT NULL, generator TEXT NOT NULL DEFAULT 'modelo',
    model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
CREATE TABLE IF NOT EXISTS reading_sessions (
    uid TEXT PRIMARY KEY, work_uid TEXT NOT NULL REFERENCES works_public(uid), title TEXT NOT NULL,
    first_ordinal REAL NOT NULL, last_ordinal REAL NOT NULL, rereading INTEGER NOT NULL DEFAULT 0,
    thread_uid TEXT REFERENCES threads(uid), status TEXT NOT NULL DEFAULT 'aberta', created_sim REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS session_members (
    session_uid TEXT NOT NULL REFERENCES reading_sessions(uid), reader_uid TEXT NOT NULL REFERENCES readers(uid),
    joined_sim REAL NOT NULL, PRIMARY KEY (session_uid, reader_uid)
);
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY, from_uid TEXT NOT NULL, to_uid TEXT NOT NULL, work_uid TEXT NOT NULL,
    outcome TEXT NOT NULL DEFAULT 'pendente', sim_time REAL NOT NULL, UNIQUE (from_uid, to_uid, work_uid)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, reader_uid TEXT NOT NULL REFERENCES readers(uid), from_author INTEGER NOT NULL,
    body TEXT NOT NULL, sim_time REAL NOT NULL, created_at TEXT NOT NULL, generator TEXT NOT NULL DEFAULT 'autor',
    model TEXT NOT NULL DEFAULT '', job_uid TEXT
);
"""


# versão 6: eventos, premiações, histórico de rankings e fanarts (parâmetros da arte procedural)
SCHEMA_V6 = """
CREATE TABLE IF NOT EXISTS events (
    uid TEXT PRIMARY KEY, work_uid TEXT REFERENCES works_public(uid), kind TEXT NOT NULL, title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '', creation_kind TEXT, start_sim REAL NOT NULL, end_sim REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'agendado', award_uid TEXT, interview_uid TEXT, created_sim REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_participants (
    event_uid TEXT NOT NULL REFERENCES events(uid), reader_uid TEXT NOT NULL REFERENCES readers(uid),
    joined_sim REAL NOT NULL, PRIMARY KEY (event_uid, reader_uid)
);
CREATE TABLE IF NOT EXISTS awards (
    uid TEXT PRIMARY KEY, title TEXT NOT NULL, work_uid TEXT REFERENCES works_public(uid), kind TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'votacao', opens_sim REAL NOT NULL, closes_sim REAL NOT NULL,
    event_uid TEXT, created_sim REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS award_categories (
    uid TEXT PRIMARY KEY, award_uid TEXT NOT NULL REFERENCES awards(uid), key TEXT NOT NULL, title TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS award_nominees (
    id INTEGER PRIMARY KEY, category_uid TEXT NOT NULL REFERENCES award_categories(uid), target_kind TEXT NOT NULL,
    target_uid TEXT NOT NULL, label TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', merit REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS award_votes (
    category_uid TEXT NOT NULL REFERENCES award_categories(uid), reader_uid TEXT NOT NULL,
    nominee_id INTEGER NOT NULL REFERENCES award_nominees(id), sim_time REAL NOT NULL,
    PRIMARY KEY (category_uid, reader_uid)
);
CREATE TABLE IF NOT EXISTS ranking_snapshots (
    id INTEGER PRIMARY KEY, category TEXT NOT NULL, work_uid TEXT NOT NULL DEFAULT '', sim_day INTEGER NOT NULL,
    data TEXT NOT NULL, UNIQUE (category, work_uid, sim_day)
);
ALTER TABLE fan_works ADD COLUMN art TEXT NOT NULL DEFAULT '{}';
"""

# versão 7: eventos de releitura, retrospectiva, aniversário e lançamento (ligados a capítulo, tópico e sessão)
SCHEMA_V7 = """
ALTER TABLE events ADD COLUMN publication_uid TEXT;
ALTER TABLE events ADD COLUMN thread_uid TEXT;
ALTER TABLE events ADD COLUMN session_uid TEXT;
CREATE INDEX IF NOT EXISTS idx_activity_kind ON activity_log(kind, detail);
"""


class CommunityError(Exception):
    pass


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class CommunityStore:
    """Conexão própria com ``comunidade.noria`` (uma por thread)."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), isolation_level=None, timeout=15, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA busy_timeout = 15000")
        mode = self.conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if str(mode).lower() != "wal":
            self.conn.execute("PRAGMA journal_mode = DELETE")
        self.conn.execute("PRAGMA synchronous = FULL")
        self._depth = 0
        self._lock = threading.RLock()
        self.migrate()

    # ---- básico ---------------------------------------------------------------------
    def migrate(self) -> None:
        v = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
        if 0 < v < SCHEMA_VERSION:  # cópia de segurança antes de atualizar um banco que já tem dados
            dest = self.path.parent / "backups" / f"{self.path.stem}-antes-da-v{SCHEMA_VERSION}.noria"
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                with sqlite3.connect(str(dest)) as out:
                    self.conn.backup(out)
        if v > SCHEMA_VERSION:
            raise CommunityError("Esta comunidade foi criada por uma versão mais nova do NÓRIA.")
        if v < 1:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA + "PRAGMA user_version = 1;COMMIT;")
        if v < 2:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V2 + "PRAGMA user_version = 2;COMMIT;")
        if v < 3:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V3 + "PRAGMA user_version = 3;COMMIT;")
        if v < 4:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V4 + "PRAGMA user_version = 4;COMMIT;")
        if v < 5:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V5 + "PRAGMA user_version = 5;COMMIT;")
        if v < 6:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V6 + "PRAGMA user_version = 6;COMMIT;")
        if v < 7:
            self.conn.executescript("BEGIN IMMEDIATE;" + SCHEMA_V7 + "PRAGMA user_version = 7;COMMIT;")

    def close(self) -> None:
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[None]:
        with self._lock:
            name = f"sp{self._depth}"
            self.conn.execute("BEGIN IMMEDIATE" if self._depth == 0 else f"SAVEPOINT {name}")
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
                self.conn.execute("COMMIT" if self._depth == 0 else f"RELEASE {name}")

    def q(self, sql: str, params: Any = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, tuple(params)).fetchall()

    def one(self, sql: str, params: Any = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, tuple(params)).fetchone()

    def val(self, sql: str, params: Any = (), default: Any = None) -> Any:
        r = self.conn.execute(sql, tuple(params)).fetchone()
        return default if r is None or r[0] is None else r[0]

    def x(self, sql: str, params: Any = ()) -> sqlite3.Cursor:
        return self.conn.execute(sql, tuple(params))

    def meta(self, key: str, default: str = "") -> str:
        v = self.val("SELECT value FROM meta WHERE key = ?", (key,))
        return default if v is None else str(v)

    def set_meta(self, key: str, value: Any) -> None:
        self.x("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
               (key, str(value)))

    def backup_to(self, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        out = sqlite3.connect(str(tmp))
        try:
            self.conn.backup(out)
        finally:
            out.close()
        tmp.replace(dest)

    # ---- relógio ---------------------------------------------------------------------
    def clock(self) -> dict[str, Any]:
        r = self.one("SELECT * FROM clock WHERE id = 1")
        if r is None:
            with self.tx():
                self.x("INSERT OR IGNORE INTO clock (id, sim_time, seed, paused, updated_at) VALUES (1, ?, ?, 1, ?)",
                       (time.time(), int(time.time()) % 100000, now_iso()))
            r = self.one("SELECT * FROM clock WHERE id = 1")
        return dict(r)

    def sim_time(self) -> float:
        return float(self.clock()["sim_time"])

    def set_sim_time(self, t: float) -> None:
        self.clock()
        self.x("UPDATE clock SET sim_time = ?, updated_at = ? WHERE id = 1", (t, now_iso()))

    def set_paused(self, paused: bool) -> None:
        self.clock()
        self.x("UPDATE clock SET paused = ?, updated_at = ? WHERE id = 1", (1 if paused else 0, now_iso()))

    # ---- projeção (único caminho de texto para dentro da comunidade) ---------------------
    def apply_projection(self, action: str, payload: dict[str, Any]) -> bool:
        """Aplica uma mensagem da outbox. Idempotente: a mesma mensagem duas vezes não duplica nada."""
        key = self._projection_key(action, payload)
        if self.val("SELECT 1 FROM projection_log WHERE key = ?", (key,)):
            return False
        with self.tx():
            if action == "versao":
                self._apply_version(payload)
            elif action == "estado":
                self.x("UPDATE publications SET status = ?, updated_at = ? WHERE uid = ?",
                       (payload["status"], now_iso(), payload["item_uid"]))
            elif action == "obra":
                self._upsert_work(payload)
            else:
                raise CommunityError(f"ação de projeção desconhecida: {action}")
            self.x("INSERT INTO projection_log (key, applied_at) VALUES (?, ?)", (key, now_iso()))
        return True

    @staticmethod
    def _projection_key(action: str, payload: dict) -> str:
        if action == "versao":
            return f"versao:{payload['version']['uid']}"
        if action == "estado":
            return f"estado:{payload['item_uid']}:{payload['status']}:{payload.get('at', '')}"
        return f"{action}:{json.dumps(payload, sort_keys=True, ensure_ascii=False)}"

    def _upsert_work(self, w: dict[str, Any]) -> None:
        now = now_iso()
        self.x("INSERT INTO projects_public (uid, name, joined_at) VALUES (?, ?, ?) ON CONFLICT(uid) DO UPDATE SET "
               "name = excluded.name", (w["project_uid"], w["project_name"], now))
        self.x("INSERT INTO works_public (uid, project_uid, title, synopsis, created_at, updated_at) VALUES "
               "(?, ?, ?, ?, ?, ?) ON CONFLICT(uid) DO UPDATE SET title = excluded.title, synopsis = excluded.synopsis, "
               "updated_at = excluded.updated_at", (w["work_uid"], w["project_uid"], w["title"], w["synopsis"], now, now))

    def _apply_version(self, d: dict[str, Any]) -> None:
        self._upsert_work(d["work"])
        from .theories import capture_before_publication
        capture_before_publication(self, d["version"]["uid"], d["version"]["title"])
        it, v = d["item"], d["version"]
        sim = self.sim_time()
        now = now_iso()
        self.x("INSERT INTO publications (uid, work_uid, kind, title, ordinal, status, author_note, current_version, "
               "first_sim, updated_at) VALUES (?, ?, ?, ?, ?, 'publicada', ?, ?, ?, ?) ON CONFLICT(uid) DO UPDATE SET "
               "title = excluded.title, kind = excluded.kind, ordinal = excluded.ordinal, status = 'publicada', "
               "author_note = excluded.author_note, current_version = excluded.current_version, "
               "updated_at = excluded.updated_at",
               (it["uid"], d["work"]["work_uid"], it["kind"], v["title"], it["ordinal"], it["author_note"], v["uid"],
                sim, now))
        self.x("INSERT INTO publication_versions (uid, publication_uid, number, change, title, content_hash, words, "
               "note, created_at, sim_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (v["uid"], it["uid"], v["number"], v["change"], v["title"], v["content_hash"], v["words"], v["note"],
                v["created_at"], sim))
        for b in d["blocks"]:
            self.x("INSERT INTO public_blocks (version_uid, position, uid, kind, html, text, hash, offset) VALUES "
                   "(?, ?, ?, ?, ?, ?, ?, ?)", (v["uid"], b["position"], b["uid"], b["kind"], b["html"], b["text"],
                                                b["hash"], b["offset"]))
        self.log(sim, "publicacao", None, it["uid"], f"{it['kind']}: {v['title']} (edição {v['number']})")

    def log(self, sim: float, kind: str, reader_uid: str | None, target_uid: str | None, detail: str = "") -> None:
        self.x("INSERT INTO activity_log (sim_time, kind, reader_uid, target_uid, detail) VALUES (?, ?, ?, ?, ?)",
               (sim, kind, reader_uid, target_uid, detail))

    # ---- consultas do corpus público -------------------------------------------------------
    def works(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.q("SELECT w.*, p.name AS project_name FROM works_public w JOIN projects_public p "
                                        "ON p.uid = w.project_uid ORDER BY w.created_at")]

    def publications(self, work_uid: str | None = None, visible_only: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM publications"
        cond, params = [], []
        if work_uid:
            cond.append("work_uid = ?")
            params.append(work_uid)
        if visible_only:
            cond.append("status = 'publicada'")
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        return [dict(r) for r in self.q(sql + " ORDER BY ordinal", params)]

    def publication(self, uid: str) -> dict[str, Any] | None:
        r = self.one("SELECT * FROM publications WHERE uid = ?", (uid,))
        return dict(r) if r else None

    def version(self, uid: str) -> dict[str, Any] | None:
        r = self.one("SELECT * FROM publication_versions WHERE uid = ?", (uid,))
        return dict(r) if r else None

    def versions(self, publication_uid: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.q("SELECT * FROM publication_versions WHERE publication_uid = ? ORDER BY number",
                                        (publication_uid,))]

    def blocks(self, version_uid: str, upto: int | None = None) -> list[dict[str, Any]]:
        if upto is None:
            rows = self.q("SELECT * FROM public_blocks WHERE version_uid = ? ORDER BY position", (version_uid,))
        else:
            rows = self.q("SELECT * FROM public_blocks WHERE version_uid = ? AND position < ? ORDER BY position",
                          (version_uid, upto))
        return [dict(r) for r in rows]

    def block(self, version_uid: str, block_uid: str) -> dict[str, Any] | None:
        r = self.one("SELECT * FROM public_blocks WHERE version_uid = ? AND uid = ?", (version_uid, block_uid))
        return dict(r) if r else None

    # ---- utilidades ---------------------------------------------------------------------
    @staticmethod
    def new_uid() -> str:
        return str(uuid.uuid4())

    def counts(self) -> dict[str, int]:
        return {
            "readers": int(self.val("SELECT COUNT(*) FROM readers", (), 0)),
            "active": int(self.val("SELECT COUNT(*) FROM readers WHERE active = 1", (), 0)),
            "publications": int(self.val("SELECT COUNT(*) FROM publications WHERE status = 'publicada'", (), 0)),
            "comments": int(self.val("SELECT COUNT(*) FROM comments WHERE status = 'visivel'", (), 0)),
            "reactions": int(self.val("SELECT COUNT(*) FROM reactions", (), 0)),
            "pending_jobs": int(self.val("SELECT COUNT(*) FROM generation_jobs WHERE status = 'pendente'", (), 0)),
        }
