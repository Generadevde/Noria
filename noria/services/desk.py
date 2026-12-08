"""Escrivaninha: escrita livre, caixa de entrada, retomar de onde parou e dar destino a um texto.

Tudo aqui opera sobre o formato de projeto já existente (tabela ``nodes``), sem mudar o esquema:
- um texto livre é um ``draft`` com ``props.livre = True``;
- a caixa de entrada é um projeto comum do NÓRIA marcado com ``meta.kind = "inbox"``;
- a posição de leitura/escrita fica nas configurações do projeto (``desk_pos``).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core.manuscript import ALLOWED_CHILDREN, KIND_LABELS, KIND_SECTION
from ..core.project import Project
from ..core.text import count_chars, count_words, now_iso
from . import richtext

INBOX_NAME = "Caixa de entrada"
FREE_PROP = "livre"
NAMING_CHOICES = {"numero": "Texto livre 1, 2, 3…", "data": "Data e hora da criação",
                  "inicio": "Primeiras palavras do texto"}
MAX_POSITIONS = 200


# ---- caixa de entrada --------------------------------------------------------------
def is_inbox(project: Project) -> bool:
    return project.get_meta("kind") == "inbox"


def inbox_folder(config) -> Path:
    saved = config.get("inbox_path") or ""
    if saved and (Path(saved) / "projeto.noria").is_file():
        return Path(saved)
    return config.projects_dir() / INBOX_NAME


def _folder_kind(folder: Path) -> str:
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{folder / 'projeto.noria'}?mode=ro", uri=True, timeout=2)
        try:
            row = con.execute("SELECT value FROM meta WHERE key = 'kind'").fetchone()
        finally:
            con.close()
        return str(row[0]) if row else ""
    except sqlite3.Error:
        return ""


def ensure_inbox(config) -> Path:
    """Garante que a caixa de entrada exista e devolve a pasta dela (sem deixá-la aberta)."""
    folder = inbox_folder(config)
    if not (folder / "projeto.noria").is_file() or _folder_kind(folder) != "inbox":
        # nunca reaproveita uma pasta do autor que por acaso tenha o mesmo nome
        p = Project.create(folder.parent, INBOX_NAME, description="Textos livres, escritos fora de um projeto.",
                           template="empty")
        p.set_meta("kind", "inbox")
        folder = p.folder
        p.close()
    config.set("inbox_path", str(folder))
    return folder


def inbox_count(config) -> int:
    """Quantos textos livres há na caixa de entrada (sem abrir o projeto para escrita)."""
    import sqlite3
    folder = inbox_folder(config)
    db = folder / "projeto.noria"
    if not db.is_file():
        return 0
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        try:
            n = con.execute("SELECT COUNT(*) FROM nodes WHERE section = 'drafts' AND kind IN ('draft', 'text') "
                            "AND trashed_at IS NULL").fetchone()[0]
        finally:
            con.close()
        return int(n)
    except sqlite3.Error:
        return 0


# ---- texto livre ---------------------------------------------------------------------
def free_title(project: Project, naming: str = "numero") -> str:
    if naming == "data":
        return "Texto livre — " + datetime.now().strftime("%d/%m/%Y %H:%M")
    n = sum(1 for r in project.db.query("SELECT props FROM nodes WHERE kind = 'draft'")
            if FREE_PROP in (r["props"] or "")) + 1
    return f"Texto livre {n}"


def create_free_text(project: Project, naming: str = "numero") -> int:
    """Cria um texto livre na raiz de “Rascunhos e textos”. Nada é perguntado antes de escrever."""
    nid = project.manuscript.create("draft", None, free_title(project, naming), section="drafts")
    project.manuscript.set_prop(nid, FREE_PROP, True)
    project.manuscript.set_prop(nid, "naming", naming)
    return nid


def maybe_name_from_start(project: Project, node_id: int) -> bool:
    """Se o autor escolheu “primeiras palavras”, dá nome ao texto livre na primeira vez que ele tiver conteúdo."""
    node = project.manuscript.get(node_id)
    if not node or not node["props"].get(FREE_PROP) or node["props"].get("naming") != "inicio":
        return False
    if node["props"].get("named"):
        return False
    words = (node["plain"] or "").split()
    if len(words) < 3:
        return False
    title = " ".join(words[:6]).strip(" ,.;:—-")
    if len(words) > 6:
        title += "…"
    props = dict(node["props"], named=True)
    project.manuscript.update(node_id, title=title, props=props)
    return True


def free_texts(project: Project) -> list[dict[str, Any]]:
    out = []
    for r in project.db.query("SELECT id, title, props, updated_at, word_count FROM nodes WHERE section = 'drafts' "
                              "AND kind IN ('draft', 'text') AND trashed_at IS NULL ORDER BY updated_at DESC"):
        try:
            props = json.loads(r["props"] or "{}")
        except ValueError:
            props = {}
        if props.get(FREE_PROP) or is_inbox(project):
            if project.manuscript.is_active(r["id"]):
                out.append({"id": r["id"], "title": r["title"], "updated_at": r["updated_at"],
                            "words": r["word_count"]})
    return out


# ---- continuar de onde parou ---------------------------------------------------------------
def remember_position(project: Project, node_id: int, pos: int, anchor: int | None = None,
                      scroll: int = 0) -> None:
    data = dict(project.setting("desk_pos") or {})
    data[str(node_id)] = {"pos": int(pos), "anchor": int(pos if anchor is None else anchor), "scroll": int(scroll),
                          "at": now_iso()}
    if len(data) > MAX_POSITIONS:
        for k, _v in sorted(data.items(), key=lambda kv: kv[1].get("at", ""))[: len(data) - MAX_POSITIONS]:
            data.pop(k, None)
    project.set_setting("desk_pos", data)


def saved_position(project: Project, node_id: int) -> dict[str, int] | None:
    v = (project.setting("desk_pos") or {}).get(str(node_id))
    return v if isinstance(v, dict) else None


def last_document(project: Project) -> int | None:
    last = project.setting("last_ref")
    if last and last[0] == "node" and len(last) > 1:
        node = project.manuscript.get(int(last[1]))
        if node and node["kind"] in ("part", "chapter", "scene", "draft", "text") and \
                project.manuscript.is_active(node["id"]):
            return node["id"]
    row = project.db.query("SELECT id FROM nodes WHERE trashed_at IS NULL AND kind IN "
                           "('chapter', 'scene', 'draft', 'text', 'part') ORDER BY updated_at DESC LIMIT 5")
    for r in row:
        if project.manuscript.is_active(r["id"]):
            return r["id"]
    return None


# ---- novo capítulo pela ordem ----------------------------------------------------------------
def next_chapter_target(project: Project, node_id: int | None) -> tuple[int | None, int | None]:
    """(pai, depois_de) para um novo capítulo a partir do item aberto: logo depois do capítulo atual."""
    m = project.manuscript
    node = m.get(node_id) if node_id else None
    if node:
        chain = [node] + list(reversed(m.ancestors(node["id"])))
        for i, n in enumerate(chain):
            if n["kind"] == "chapter":
                return n["parent_id"], n["id"]
            if n["kind"] in ("part", "book"):
                return n["id"], None
    books = m.books()
    if books:
        return books[-1]["id"], None
    return None, None


# ---- destino de um texto --------------------------------------------------------------------
def place(project: Project, node_id: int, new_kind: str, parent_id: int | None, after_id: int | None = None) -> None:
    """Muda o tipo e o lugar de um texto mantendo a identidade (id, versões, relações, menções)."""
    m = project.manuscript
    node = m.get(node_id)
    if not node:
        raise ValueError("texto inexistente")
    if new_kind not in KIND_LABELS or new_kind in ("book", "folder"):
        raise ValueError("destino inválido")
    kids = m.children(node_id)
    if kids and any(k["kind"] not in ALLOWED_CHILDREN.get(new_kind, set()) for k in kids):
        raise ValueError("este texto tem itens dentro que não caberiam no novo tipo")
    parent = m.get(parent_id) if parent_id else None
    section = parent["section"] if parent else KIND_SECTION[new_kind]
    if not m.can_contain(parent["kind"] if parent else None, new_kind, section):
        raise ValueError(f"um {KIND_LABELS[new_kind].lower()} não pode ficar aí")
    if parent_id is not None and (parent_id == node_id or parent_id in m.descendant_ids(node_id)):
        raise ValueError("um item não pode entrar dentro de si mesmo")
    with project.db.transaction():
        pos = m._position_for_new(parent_id, section, after_id)
        project.db.execute("UPDATE nodes SET kind = ?, section = ?, parent_id = ?, position = ?, updated_at = ? "
                           "WHERE id = ?", (new_kind, section, parent_id, pos, now_iso(), node_id))
        sub = m.descendant_ids(node_id)
        if sub:
            marks = ",".join("?" * len(sub))
            project.db.execute(f"UPDATE nodes SET section = ? WHERE id IN ({marks})", (section, *sub))
    project.notify("tree", section=node["section"])
    project.notify("tree", section=section)
    project.notify("node", id=node_id, fields={"kind"})


def split_preview(project: Project, node_id: int, mode: str) -> list[tuple[str, str]]:
    node = project.manuscript.get(node_id)
    if not node:
        return []
    base = node["title"] if mode == "separator" else node["title"]
    return richtext.split_html(node["content"], mode, base, project.setting("separator") or "* * *")


def split(project: Project, node_id: int, mode: str, into_kind: str | None = None,
          parent_id: int | None = -1) -> list[int]:
    """Divide um texto em vários. O original vira o primeiro pedaço (mantém a identidade);
    os demais são criados logo depois dele, do mesmo tipo (ou ``into_kind``)."""
    m = project.manuscript
    node = m.get(node_id)
    if not node:
        raise ValueError("texto inexistente")
    pieces = split_preview(project, node_id, mode)
    if len(pieces) < 2:
        raise ValueError("não há onde dividir este texto")
    kind = into_kind or node["kind"]
    if parent_id == -1:
        parent_id = node["parent_id"]
    project.revisions.snapshot("node", node_id, node["title"], node["content"], node["word_count"],
                               "antes de dividir", force=True)
    ids = []
    if kind != node["kind"] or parent_id != node["parent_id"]:
        place(project, node_id, kind, parent_id)
    first_title, first_html = pieces[0]
    m.save_content(node_id, first_html, richtext.html_plain(first_html), count_progress=False)
    m.update(node_id, title=first_title)
    ids.append(node_id)
    after = node_id
    for title, html in pieces[1:]:
        nid = m.create(kind, parent_id, title, section=None if parent_id else KIND_SECTION[kind], after_id=after,
                       content=html, plain=richtext.html_plain(html))
        ids.append(nid)
        after = nid
    return ids


def merge(project: Project, src_id: int, dst_id: int, with_separator: bool = True) -> None:
    """Acrescenta o texto ``src`` ao final de ``dst``. A versão anterior de ``dst`` vai para o histórico e
    ``src`` vai para a lixeira (pode ser restaurado)."""
    m = project.manuscript
    src, dst = m.get(src_id), m.get(dst_id)
    if not src or not dst or src_id == dst_id:
        raise ValueError("escolha dois textos diferentes")
    if m.children(src_id):
        raise ValueError("este texto tem itens dentro; mova-os antes de juntar")
    project.revisions.snapshot("node", dst_id, dst["title"], dst["content"], dst["word_count"],
                               "antes de juntar", force=True)
    sep = (project.setting("separator") or "* * *") if with_separator else None
    html = richtext.merge_html(dst["content"], src["content"], sep)
    m.save_content(dst_id, html, richtext.html_plain(html), count_progress=False)
    m.trash(src_id)


@dataclass
class TransferReport:
    new_id: int = 0
    revisions: int = 0
    left_behind: list[str] = field(default_factory=list)


def transfer_preview(src: Project, node_id: int) -> TransferReport:
    rep = TransferReport()
    ids = [node_id] + src.manuscript.descendant_ids(node_id)
    marks = ",".join("?" * len(ids))
    rels = src.db.scalar(f"SELECT COUNT(*) FROM relations WHERE (src_type = 'node' AND src_id IN ({marks})) OR "
                         f"(dst_type = 'node' AND dst_id IN ({marks}))", (*ids, *ids), 0)
    media = src.db.scalar(f"SELECT COUNT(*) FROM media_links WHERE target_type = 'node' AND target_id IN ({marks})",
                          ids, 0)
    rep.revisions = int(src.db.scalar(f"SELECT COUNT(*) FROM revisions WHERE target_type = 'node' AND target_id IN "
                                      f"({marks})", ids, 0))
    if rels:
        rep.left_behind.append(f"{rels} relação(ões) com fichas deste projeto (as fichas não existem no outro)")
    if media:
        rep.left_behind.append(f"{media} imagem(ns) associada(s)")
    return rep


def copy_to_project(src: Project, node_id: int, dst: Project, kind: str, parent_id: int | None) -> TransferReport:
    """Copia um texto (com o que estiver dentro e o histórico de versões) para outro projeto.
    A cópia é uma identidade nova; o original não é alterado."""
    rep = transfer_preview(src, node_id)
    node = src.manuscript.get(node_id)
    if not node:
        raise ValueError("texto inexistente")

    def copy_tree(s_node: dict, d_parent: int | None, d_kind: str) -> int:
        new_id = dst.manuscript.create(d_kind, d_parent, s_node["title"],
                                       section=None if d_parent else KIND_SECTION[d_kind],
                                       content=s_node["content"], plain=s_node["plain"])
        dst.manuscript.update(new_id, synopsis=s_node["synopsis"], notes=s_node["notes"], status=s_node["status"],
                              label_color=s_node["label_color"], word_goal=s_node["word_goal"])
        with dst.db.transaction():
            for r in src.db.query("SELECT created_at, title, content, word_count, reason FROM revisions "
                                  "WHERE target_type = 'node' AND target_id = ? ORDER BY created_at", (s_node["id"],)):
                dst.db.insert("revisions", {"target_type": "node", "target_id": new_id, **dict(r)})
        for child in src.manuscript.children(s_node["id"]):
            full = src.manuscript.get(child["id"])
            if full:
                copy_tree(full, new_id, full["kind"])
        return new_id

    rep.new_id = copy_tree(node, parent_id, kind)
    return rep


def move_to_project(src: Project, node_id: int, dst: Project, kind: str, parent_id: int | None) -> TransferReport:
    """Copia para o outro projeto e só então manda o original para a lixeira (restaurável)."""
    rep = copy_to_project(src, node_id, dst, kind, parent_id)
    if dst.manuscript.get(rep.new_id):
        src.manuscript.trash(node_id)
    return rep


def words_of(html: str) -> tuple[int, int]:
    plain = richtext.html_plain(html)
    return count_words(plain), count_chars(plain)
