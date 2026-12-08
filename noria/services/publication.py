"""Publicação local: preparar, publicar edições imutáveis, erratas, fila, arquivamento e outbox.

Dados no ``projeto.noria`` em tabelas **aditivas** (``pub_*``). O NÓRIA 1.0.0 continua abrindo o projeto
(ignora tabelas que não conhece) e o ``user_version`` do esquema principal não muda. A versão destas
tabelas fica em ``meta['ext.publicacao']``.

Garantias:
- cada edição publicada é um snapshot congelado (gatilhos SQL impedem UPDATE em edições e blocos);
- a edição tem parágrafos (blocos) com UID e hash; blocos idênticos à edição anterior mantêm o UID;
- o que vai para a comunidade sai por uma *outbox* na mesma transação da publicação, com chave idempotente,
  e contém apenas texto autorizado — nunca ids de rascunho, notas, fichas ou caminhos de arquivo.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any

from ..core.manuscript import DOCUMENT_KINDS, KIND_LABELS
from ..core.project import Project
from ..core.text import count_words, now_iso

EXT_KEY = "ext.publicacao"
EXT_VERSION = 1
KINDS = {"capitulo": "Capítulo", "prologo": "Prólogo", "epilogo": "Epílogo", "conto": "Conto",
         "texto_livre": "Texto livre", "extra": "Extra", "parte": "Parte", "livro": "Livro completo",
         "anuncio": "Anúncio"}
STATUS_LABELS = {"preparada": "Na fila (não publicada)", "publicada": "Publicada", "arquivada": "Arquivada",
                 "retirada": "Retirada de circulação", "cancelada": "Cancelada"}
CHANGE_LABELS = {"primeira": "Primeira edição", "errata": "Errata", "nova_edicao": "Nova edição"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pub_works (
    id          INTEGER PRIMARY KEY,
    uid         TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    synopsis    TEXT NOT NULL DEFAULT '',
    source_node INTEGER,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    archived_at TEXT
);
CREATE TABLE IF NOT EXISTS pub_items (
    id              INTEGER PRIMARY KEY,
    uid             TEXT NOT NULL UNIQUE,
    work_id         INTEGER NOT NULL REFERENCES pub_works(id),
    kind            TEXT NOT NULL,
    title           TEXT NOT NULL,
    ordinal         REAL NOT NULL,
    status          TEXT NOT NULL,
    source          TEXT NOT NULL DEFAULT '{}',
    author_note     TEXT NOT NULL DEFAULT '',
    current_version INTEGER,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    published_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_pub_items_work ON pub_items(work_id, ordinal);
CREATE TABLE IF NOT EXISTS pub_versions (
    id           INTEGER PRIMARY KEY,
    uid          TEXT NOT NULL UNIQUE,
    item_id      INTEGER NOT NULL REFERENCES pub_items(id),
    number       INTEGER NOT NULL,
    change       TEXT NOT NULL,
    title        TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    words        INTEGER NOT NULL,
    note         TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    UNIQUE (item_id, number)
);
CREATE TABLE IF NOT EXISTS pub_blocks (
    id         INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES pub_versions(id),
    uid        TEXT NOT NULL,
    position   INTEGER NOT NULL,
    kind       TEXT NOT NULL,
    html       TEXT NOT NULL,
    text       TEXT NOT NULL,
    hash       TEXT NOT NULL,
    offset     INTEGER NOT NULL,
    UNIQUE (version_id, position)
);
CREATE TABLE IF NOT EXISTS pub_outbox (
    id         INTEGER PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,
    action     TEXT NOT NULL,
    payload    TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pendente',
    attempts   INTEGER NOT NULL DEFAULT 0,
    error      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    done_at    TEXT
);
CREATE TRIGGER IF NOT EXISTS pub_versions_imutaveis BEFORE UPDATE ON pub_versions
BEGIN SELECT RAISE(ABORT, 'edição publicada é imutável'); END;
CREATE TRIGGER IF NOT EXISTS pub_blocks_imutaveis BEFORE UPDATE ON pub_blocks
BEGIN SELECT RAISE(ABORT, 'edição publicada é imutável'); END;
CREATE TRIGGER IF NOT EXISTS pub_blocks_sem_apagar BEFORE DELETE ON pub_blocks
BEGIN SELECT RAISE(ABORT, 'edição publicada é imutável'); END;
"""


def ensure_schema(p: Project) -> None:
    """Cria as tabelas de publicação se faltarem. Antes da primeira vez, faz um backup de segurança."""
    if p.get_meta(EXT_KEY) == str(EXT_VERSION):
        return
    try:
        from ..core import backup as bk
        bk.auto_backup(p, "antes-da-publicacao")
    except Exception:  # noqa: BLE001 — backup falhou: não cria nada
        raise
    with p.db.transaction():
        for stmt in _statements(SCHEMA):
            p.db.execute(stmt)
        p.set_meta(EXT_KEY, str(EXT_VERSION))


def _statements(script: str) -> list[str]:
    out, buf = [], []
    in_trigger = False
    for line in script.strip().splitlines():
        buf.append(line)
        s = line.strip().upper()
        if s.startswith("CREATE TRIGGER"):
            in_trigger = True
        if (in_trigger and s.endswith("END;")) or (not in_trigger and s.endswith(";")):
            out.append("\n".join(buf))
            buf, in_trigger = [], False
    return out


def has_schema(p: Project) -> bool:
    return p.get_meta(EXT_KEY) == str(EXT_VERSION)


def project_uid(p: Project) -> str:
    uid = p.get_meta("uuid")
    if not uid:
        uid = str(uuid.uuid4())
        p.set_meta("uuid", uid)
    return uid


# ---- blocos ------------------------------------------------------------------------
def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def text_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


@dataclass
class PBlock:
    kind: str          # p | h | quote | li | break
    html: str          # HTML seguro (só <b>, <i>, <u>, <s>)
    text: str
    level: int = 0

    @property
    def hash(self) -> str:
        return text_hash(f"{self.kind}:{self.text}")


def _run_html(r) -> str:
    t = _html.escape(r.text).replace("\n", "<br>")
    for flag, tag in ((r.s, "s"), (r.u, "u"), (r.i, "i"), (r.b, "b")):
        if flag:
            t = f"<{tag}>{t}</{tag}>"
    return t


def blocks_from_html(html: str, separator: str = "* * *") -> list[PBlock]:
    """Texto do editor → blocos públicos. [[referências]] viram texto simples; nada privado passa."""
    from ..export.builders import html_to_blocks
    out: list[PBlock] = []
    for b in html_to_blocks(html, separator):
        if b.kind == "break":
            out.append(PBlock("break", _html.escape(separator), separator))
        elif b.kind in ("p", "h", "quote", "li"):
            text = b.text
            if not text.strip():
                continue
            out.append(PBlock(b.kind, "".join(_run_html(r) for r in b.runs), text, b.level))
    return out


# ---- composição -------------------------------------------------------------------------
@dataclass
class Part:
    node_id: int
    title: str
    kind: str
    words: int
    included: bool = True


@dataclass
class Prepared:
    title: str
    kind: str
    parts: list[Part] = field(default_factory=list)
    blocks: list[PBlock] = field(default_factory=list)
    words: int = 0
    source: dict = field(default_factory=dict)

    def describe(self) -> str:
        inc = [pt for pt in self.parts if pt.included]
        if len(inc) <= 1 and self.source.get("range"):
            return "Somente o trecho selecionado."
        lines = [f"{i}. {KIND_LABELS.get(pt.kind, '')} “{pt.title}” ({pt.words} palavras)"
                 for i, pt in enumerate(inc, 1)]
        if len(inc) > 1:
            lines.append("Entre um texto e outro entra o separador de cena.")
        return "\n".join(lines)


def compose(p: Project, node_id: int, include: list[int] | None = None, sel: tuple[int, int] | None = None,
            title: str | None = None, kind: str | None = None) -> Prepared:
    """Monta exatamente o que será publicado a partir do manuscrito.

    - capítulo com cenas: texto próprio do capítulo + cenas em ordem, com separador entre eles;
    - ``include``: lista explícita de ids a incluir (os demais ficam de fora);
    - ``sel``: intervalo de caracteres de um único texto (publica só a seleção, nada além dela).
    """
    m = p.manuscript
    node = m.get(node_id)
    if not node:
        raise ValueError("texto inexistente")
    sep = p.setting("separator") or "* * *"
    parts: list[Part] = []

    def add(n: dict) -> None:
        if n["kind"] in DOCUMENT_KINDS:
            parts.append(Part(n["id"], n["title"], n["kind"], int(n["word_count"])))
        for ch in m.children(n["id"]):
            full = m.get(ch["id"])
            if full and full["kind"] in ("scene", "chapter", "part", "draft", "text"):
                add(full)

    add(node)
    if include is not None:
        for pt in parts:
            pt.included = pt.node_id in include
    blocks: list[PBlock] = []
    source: dict[str, Any] = {"node": node_id, "include": [pt.node_id for pt in parts if pt.included]}
    if sel is not None:
        from . import richtext
        html = richtext.selection_html(node["content"], int(sel[0]), int(sel[1]))
        blocks = blocks_from_html(html, sep)
        source["range"] = [int(sel[0]), int(sel[1])]
        parts = [Part(node_id, node["title"], node["kind"], sum(count_words(b.text) for b in blocks))]
    else:
        first = True
        for pt in parts:
            if not pt.included:
                continue
            n = m.get(pt.node_id)
            bl = blocks_from_html(n["content"] if n else "", sep)
            if not bl:
                continue
            if not first:
                blocks.append(PBlock("break", _html.escape(sep), sep))
            first = False
            blocks.extend(bl)
    words = sum(count_words(b.text) for b in blocks if b.kind != "break")
    default_kind = {"chapter": "capitulo", "scene": "capitulo", "part": "parte", "draft": "conto",
                    "text": "conto"}.get(node["kind"], "capitulo")
    return Prepared(title or node["title"], kind or default_kind, parts, blocks, words, source)


# ---- obras -------------------------------------------------------------------------------
def works(p: Project, include_archived: bool = False) -> list[dict[str, Any]]:
    if not has_schema(p):
        return []
    sql = "SELECT * FROM pub_works" + ("" if include_archived else " WHERE archived_at IS NULL") + " ORDER BY id"
    return [dict(r) for r in p.db.query(sql)]


def work_for_node(p: Project, node_id: int) -> dict[str, Any] | None:
    """A obra que corresponde ao livro do texto (se já existir)."""
    if not has_schema(p):
        return None
    m = p.manuscript
    chain = [m.get(node_id)] + [m.get(a["id"]) for a in reversed(m.ancestors(node_id))]
    for n in chain:
        if n and n["kind"] == "book":
            r = p.db.one("SELECT * FROM pub_works WHERE source_node = ? AND archived_at IS NULL", (n["id"],))
            return dict(r) if r else None
    return None


def book_of(p: Project, node_id: int) -> dict | None:
    m = p.manuscript
    for n in [m.get(node_id)] + [m.get(a["id"]) for a in reversed(m.ancestors(node_id))]:
        if n and n["kind"] == "book":
            return n
    return None


def create_work(p: Project, title: str, source_node: int | None = None, synopsis: str = "") -> int:
    ensure_schema(p)
    now = now_iso()
    with p.db.transaction():
        wid = p.db.insert("pub_works", {"uid": str(uuid.uuid4()), "title": title.strip() or "Obra sem título",
                                        "synopsis": synopsis, "source_node": source_node, "created_at": now,
                                        "updated_at": now})
    p.notify("publications")
    return wid


def update_work(p: Project, work_id: int, **values: Any) -> None:
    clean = {k: v for k, v in values.items() if k in ("title", "synopsis")}
    if not clean:
        return
    clean["updated_at"] = now_iso()
    with p.db.transaction():
        p.db.update("pub_works", work_id, clean)
        w = dict(p.db.one("SELECT * FROM pub_works WHERE id = ?", (work_id,)))
        if p.db.scalar("SELECT COUNT(*) FROM pub_items WHERE work_id = ? AND status IN ('publicada', 'arquivada')",
                       (work_id,), 0):
            _outbox(p, f"obra:{w['uid']}:{w['updated_at']}", "obra", _work_payload(p, w))
    p.notify("publications")


def items(p: Project, work_id: int | None = None, statuses: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    if not has_schema(p):
        return []
    sql = "SELECT * FROM pub_items"
    cond, params = [], []
    if work_id is not None:
        cond.append("work_id = ?")
        params.append(work_id)
    if statuses:
        cond.append("status IN (%s)" % ",".join("?" * len(statuses)))
        params.extend(statuses)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY ordinal, id"
    out = []
    for r in p.db.query(sql, params):
        d = dict(r)
        d["source"] = json.loads(d["source"] or "{}")
        out.append(d)
    return out


def item(p: Project, item_id: int) -> dict[str, Any] | None:
    r = p.db.one("SELECT * FROM pub_items WHERE id = ?", (item_id,)) if has_schema(p) else None
    if not r:
        return None
    d = dict(r)
    d["source"] = json.loads(d["source"] or "{}")
    return d


def versions(p: Project, item_id: int) -> list[dict[str, Any]]:
    return [dict(r) for r in p.db.query("SELECT * FROM pub_versions WHERE item_id = ? ORDER BY number", (item_id,))]


def version(p: Project, version_id: int) -> dict[str, Any] | None:
    r = p.db.one("SELECT * FROM pub_versions WHERE id = ?", (version_id,)) if has_schema(p) else None
    return dict(r) if r else None


def version_blocks(p: Project, version_id: int) -> list[dict[str, Any]]:
    return [dict(r) for r in p.db.query("SELECT * FROM pub_blocks WHERE version_id = ? ORDER BY position",
                                        (version_id,))]


def published_for_node(p: Project, node_id: int) -> list[dict[str, Any]]:
    """Publicações que saíram deste texto (para avisar o autor ao editar algo já publicado)."""
    out = []
    for it in items(p):
        src = it["source"]
        if node_id == src.get("node") or node_id in (src.get("include") or []):
            out.append(it)
    return out


# ---- preparar / publicar -----------------------------------------------------------------
def next_ordinal(p: Project, work_id: int) -> float:
    v = p.db.scalar("SELECT MAX(ordinal) FROM pub_items WHERE work_id = ? AND status != 'cancelada'", (work_id,))
    return float(v or 0) + 1.0


def prepare(p: Project, work_id: int, prep: Prepared, note: str = "", ordinal: float | None = None) -> int:
    """Guarda a publicação na fila, sem publicar (nada vai para a comunidade)."""
    ensure_schema(p)
    now = now_iso()
    with p.db.transaction():
        iid = p.db.insert("pub_items", {
            "uid": str(uuid.uuid4()), "work_id": work_id, "kind": prep.kind, "title": prep.title.strip() or "Sem título",
            "ordinal": ordinal if ordinal is not None else next_ordinal(p, work_id), "status": "preparada",
            "source": json.dumps(prep.source, ensure_ascii=False), "author_note": note, "created_at": now,
            "updated_at": now})
    p.notify("publications")
    return iid


def publish(p: Project, item_id: int, prep: Prepared, change: str = "primeira", note: str = "") -> int:
    """Cria uma edição imutável e a mensagem de outbox na MESMA transação. Devolve o id da edição."""
    ensure_schema(p)
    it = item(p, item_id)
    if not it:
        raise ValueError("publicação inexistente")
    if it["status"] in ("cancelada",):
        raise ValueError("esta publicação foi cancelada")
    if not [b for b in prep.blocks if b.kind != "break"]:
        raise ValueError("não há texto para publicar")
    prev = p.db.one("SELECT * FROM pub_versions WHERE item_id = ? ORDER BY number DESC LIMIT 1", (item_id,))
    prev_uids: dict[str, list[str]] = {}
    if prev:
        for b in version_blocks(p, prev["id"]):
            prev_uids.setdefault(b["hash"], []).append(b["uid"])
    number = (prev["number"] + 1) if prev else 1
    if prev and change == "primeira":
        change = "nova_edicao"
    content = "\n".join(f"{b.kind}:{normalize(b.text)}" for b in prep.blocks)
    chash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if prev and prev["content_hash"] == chash and prev["title"] == prep.title:
        raise ValueError("o texto é igual ao da edição atual; nada mudou")
    now = now_iso()
    with p.db.transaction():
        vuid = str(uuid.uuid4())
        vid = p.db.insert("pub_versions", {"uid": vuid, "item_id": item_id, "number": number, "change": change,
                                           "title": prep.title, "content_hash": chash, "words": prep.words,
                                           "note": note, "created_at": now})
        offset = 0
        used: set[str] = set()
        for pos, b in enumerate(prep.blocks):
            h = b.hash
            cands = [u for u in prev_uids.get(h, []) if u not in used]
            buid = cands[0] if cands else str(uuid.uuid4())
            used.add(buid)
            p.db.insert("pub_blocks", {"version_id": vid, "uid": buid, "position": pos, "kind": b.kind,
                                       "html": b.html, "text": b.text, "hash": h, "offset": offset})
            offset += len(b.text) + 1
        p.db.execute("UPDATE pub_items SET status = 'publicada', current_version = ?, title = ?, updated_at = ?, "
                     "published_at = COALESCE(published_at, ?), source = ? WHERE id = ?",
                     (vid, prep.title, now, now, json.dumps(prep.source, ensure_ascii=False), item_id))
        w = dict(p.db.one("SELECT * FROM pub_works WHERE id = ?", (it["work_id"],)))
        _outbox(p, f"versao:{vuid}", "versao", _version_payload(p, w, item(p, item_id), vid))
    p.notify("publications")
    return vid


def publish_new(p: Project, work_id: int, prep: Prepared, note: str = "", ordinal: float | None = None) -> int:
    iid = prepare(p, work_id, prep, note, ordinal)
    return publish(p, iid, prep, "primeira", note)


def set_status(p: Project, item_id: int, status: str) -> None:
    """arquivada (mantém histórico) · retirada (sem novas leituras) · publicada (volta a circular)
    · cancelada (só para itens da fila). Nenhuma opção apaga o manuscrito ou as edições."""
    it = item(p, item_id)
    if not it or status not in STATUS_LABELS:
        raise ValueError("estado inválido")
    if status == "cancelada" and it["status"] != "preparada":
        raise ValueError("só dá para cancelar o que ainda está na fila")
    if status == "publicada" and not it["current_version"]:
        raise ValueError("ainda não há edição publicada")
    with p.db.transaction():
        p.db.execute("UPDATE pub_items SET status = ?, updated_at = ? WHERE id = ?", (status, now_iso(), item_id))
        if it["current_version"]:
            at = now_iso()
            _outbox(p, f"estado:{it['uid']}:{status}:{at}", "estado", {"item_uid": it["uid"], "status": status, "at": at})
    p.notify("publications")


def reorder_queue(p: Project, work_id: int, ordered_item_ids: list[int]) -> None:
    """Reordena só os itens ainda não publicados; os publicados mantêm a ordem que os leitores viram."""
    published = [i for i in items(p, work_id) if i["status"] != "preparada"]
    base = max([i["ordinal"] for i in published] + [0.0])
    with p.db.transaction():
        for n, iid in enumerate(ordered_item_ids, start=1):
            p.db.execute("UPDATE pub_items SET ordinal = ? WHERE id = ? AND status = 'preparada'", (base + n, iid))
    p.notify("publications")


def update_item(p: Project, item_id: int, **values: Any) -> None:
    clean = {k: v for k, v in values.items() if k in ("title", "kind", "author_note")}
    it = item(p, item_id)
    if not clean or not it:
        return
    if it["status"] != "preparada" and "title" in clean:
        clean.pop("title")  # título de algo publicado muda só com nova edição
    clean["updated_at"] = now_iso()
    with p.db.transaction():
        p.db.update("pub_items", item_id, clean)
    p.notify("publications")


# ---- outbox → projeção pública --------------------------------------------------------------
def _work_payload(p: Project, w: dict) -> dict:
    return {"project_uid": project_uid(p), "project_name": p.name, "work_uid": w["uid"], "title": w["title"],
            "synopsis": w["synopsis"]}


def _version_payload(p: Project, w: dict, it: dict, vid: int) -> dict:
    v = version(p, vid)
    return {
        "work": _work_payload(p, w),
        "item": {"uid": it["uid"], "kind": it["kind"], "title": it["title"], "ordinal": it["ordinal"],
                 "author_note": it["author_note"], "status": it["status"]},
        "version": {"uid": v["uid"], "number": v["number"], "change": v["change"], "title": v["title"],
                    "content_hash": v["content_hash"], "words": v["words"], "note": v["note"],
                    "created_at": v["created_at"]},
        "blocks": [{"uid": b["uid"], "position": b["position"], "kind": b["kind"], "html": b["html"],
                    "text": b["text"], "hash": b["hash"], "offset": b["offset"]} for b in version_blocks(p, vid)],
    }


def _outbox(p: Project, key: str, action: str, payload: dict) -> None:
    p.db.execute("INSERT OR IGNORE INTO pub_outbox (key, action, payload, created_at) VALUES (?, ?, ?, ?)",
                 (key, action, json.dumps(payload, ensure_ascii=False), now_iso()))


def pending_outbox(p: Project) -> list[dict[str, Any]]:
    if not has_schema(p):
        return []
    return [dict(r) for r in p.db.query("SELECT * FROM pub_outbox WHERE status = 'pendente' ORDER BY id")]


def mark_outbox(p: Project, outbox_id: int, ok: bool, err: str = "") -> None:
    if ok:
        p.db.execute("UPDATE pub_outbox SET status = 'entregue', done_at = ?, error = '' WHERE id = ?",
                     (now_iso(), outbox_id))
    else:
        p.db.execute("UPDATE pub_outbox SET attempts = attempts + 1, error = ? WHERE id = ?", (err[:500], outbox_id))


def redeliver_all(p: Project, store) -> int:
    """Depois de restaurar a comunidade: reenvia TODO o histórico de publicações deste projeto, em ordem. A projeção é
    idempotente, então só entra o que a cópia restaurada ainda não tinha."""
    if not has_schema(p):
        return 0
    n = 0
    for row in p.db.query("SELECT * FROM pub_outbox ORDER BY id"):
        if store.apply_projection(row["action"], json.loads(row["payload"])):
            n += 1
        if row["status"] != "entregue":
            mark_outbox(p, row["id"], True)
    if n:
        p.notify("publications")
    return n


def reconcile(p: Project, store) -> tuple[int, int]:
    """Entrega à comunidade tudo o que ficou pendente (inclusive após queda). Idempotente."""
    ok = fail = 0
    for row in pending_outbox(p):
        try:
            store.apply_projection(row["action"], json.loads(row["payload"]))
            mark_outbox(p, row["id"], True)
            ok += 1
        except Exception as exc:  # noqa: BLE001 — registra e tenta de novo depois
            mark_outbox(p, row["id"], False, str(exc))
            fail += 1
    if ok:
        p.notify("publications")
    return ok, fail
