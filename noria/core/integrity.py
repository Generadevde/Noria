"""Verificação de integridade e reparo do projeto."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .manuscript import ALLOWED_CHILDREN, SECTION_ROOT_KINDS
from .media import file_sha256
from .project import Project
from .text import count_chars, count_words


@dataclass
class Issue:
    severity: str          # "erro" | "aviso" | "info"
    message: str
    fix: Callable[[], None] | None = None


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity in ("erro", "aviso") for i in self.issues)

    @property
    def fixable(self) -> list[Issue]:
        return [i for i in self.issues if i.fix]


def check(project: Project, deep: bool = False) -> Report:
    rep = Report()
    db = project.db

    problems = db.quick_check()
    rep.checked.append("Estrutura do banco de dados")
    for msg in problems[:20]:
        rep.issues.append(Issue("erro", f"Banco de dados: {msg}. Restaure um backup em Ferramentas › Backups."))

    rep.checked.append("Chaves e vínculos internos")
    fk = db.foreign_key_problems()
    if fk:
        rep.issues.append(Issue("aviso", f"{len(fk)} vínculo(s) interno(s) quebrado(s).", lambda: _fix_fk(project)))

    rep.checked.append("Hierarquia do manuscrito")
    nodes = {r["id"]: dict(r) for r in db.query("SELECT id, parent_id, kind, section, title FROM nodes")}
    for n in nodes.values():
        parent = nodes.get(n["parent_id"]) if n["parent_id"] is not None else None
        if n["parent_id"] is not None and parent is None:
            rep.issues.append(Issue("aviso", f"“{n['title']}” aponta para um item que não existe.",
                                    _mover_raiz(project, n["id"])))
            continue
        # ciclos
        seen, cur = set(), n["parent_id"]
        while cur is not None and cur in nodes and cur not in seen:
            seen.add(cur)
            cur = nodes[cur]["parent_id"]
        if cur is not None and cur in seen:
            rep.issues.append(Issue("erro", f"“{n['title']}” está num laço de pastas.", _mover_raiz(project, n["id"])))
            continue
        allowed = (SECTION_ROOT_KINDS.get(n["section"], set()) if parent is None
                   else ALLOWED_CHILDREN.get(parent["kind"], set()))
        if n["kind"] not in allowed or (parent and parent["section"] != n["section"]):
            rep.issues.append(Issue("aviso", f"“{n['title']}” está num lugar incompatível com seu tipo.",
                                    _mover_raiz(project, n["id"])))

    rep.checked.append("Contagem de palavras")
    wrong = [r["id"] for r in db.query("SELECT id, plain, word_count, char_count FROM nodes")
             if count_words(r["plain"]) != r["word_count"]]
    if wrong:
        rep.issues.append(Issue("info", f"Contagem de palavras desatualizada em {len(wrong)} texto(s).",
                                lambda: _fix_counts(project)))

    rep.checked.append("Relações entre registros")
    dangling = project.relations.dangling()
    if dangling:
        rep.issues.append(Issue("aviso", f"{len(dangling)} relação(ões) apontam para itens excluídos.",
                                lambda: _fix_relations(project)))

    rep.checked.append("Imagens e arquivos")
    missing = project.media.missing_files()
    for m in missing[:30]:
        rep.issues.append(Issue("erro", f"Arquivo ausente: “{m['title'] or m['filename']}” "
                                        f"({m['rel_path']}). Reimporte o arquivo original para recuperá-lo."))
    orphans = project.media.orphan_files()
    if orphans:
        rep.issues.append(Issue("aviso", f"{len(orphans)} arquivo(s) na pasta de mídia não estão cadastrados.",
                                lambda: _fix_orphans(project, orphans)))
    if deep:
        rep.checked.append("Conteúdo dos arquivos (SHA-256)")
        for m in project.media.corrupted_files()[:30]:
            rep.issues.append(Issue("erro", f"Arquivo alterado ou corrompido: “{m['title'] or m['filename']}”."))

    rep.checked.append("Índice de pesquisa")
    expected = _expected_index_count(project)
    actual = project.search.count()
    if expected != actual:
        rep.issues.append(Issue("info", f"Índice de pesquisa desatualizado ({actual} de {expected} itens).",
                                lambda: project.search.rebuild()))
    return rep


def _expected_index_count(project: Project) -> int:
    return (len(project.manuscript.flat()) + len(project.encyclopedia.entries()) + len(project.notes.all_active())
            + len(project.timeline.events()) + len(project.media.list()))


def _mover_raiz(project: Project, node_id: int) -> Callable[[], None]:
    def fix() -> None:
        n = project.manuscript.get(node_id)
        if not n:
            return
        if n["kind"] in SECTION_ROOT_KINDS["manuscript"]:
            section = "manuscript"
        elif n["kind"] in SECTION_ROOT_KINDS["drafts"]:
            section = "drafts"
        else:
            # capítulos/cenas/partes soltos viram textos independentes para não sumirem
            project.db.execute("UPDATE nodes SET kind = 'text' WHERE id = ? AND kind IN ('scene','chapter','part') "
                               "AND NOT EXISTS (SELECT 1 FROM nodes c WHERE c.parent_id = nodes.id)", (node_id,))
            n = project.manuscript.get(node_id)
            section = "drafts" if n and n["kind"] == "text" else n["section"]
            if n and n["kind"] not in SECTION_ROOT_KINDS[section]:
                project.db.execute("UPDATE nodes SET kind = 'folder' WHERE id = ?", (node_id,))
                section = "drafts"
        project.db.execute("UPDATE nodes SET parent_id = NULL, section = ? WHERE id = ?", (section, node_id))
        for d in project.manuscript.descendant_ids(node_id):
            project.db.execute("UPDATE nodes SET section = ? WHERE id = ?", (section, d))
    return fix


def _fix_fk(project: Project) -> None:
    db = project.db
    with db.transaction():
        db.execute("DELETE FROM media_links WHERE media_id NOT IN (SELECT id FROM media)")
        db.execute("UPDATE entries SET image_id = NULL WHERE image_id IS NOT NULL AND image_id NOT IN "
                   "(SELECT id FROM media)")
        db.execute("UPDATE nodes SET parent_id = NULL WHERE parent_id IS NOT NULL AND parent_id NOT IN "
                   "(SELECT id FROM nodes)")
        db.execute("UPDATE notes SET parent_id = NULL WHERE parent_id IS NOT NULL AND parent_id NOT IN "
                   "(SELECT id FROM notes)")
        cat = project.encyclopedia.category_by_key("characters")
        if cat:
            db.execute("UPDATE entries SET category_id = ? WHERE category_id NOT IN (SELECT id FROM categories)",
                       (cat["id"],))
        tl = project.timeline.ensure_default()
        db.execute("UPDATE events SET timeline_id = ? WHERE timeline_id NOT IN (SELECT id FROM timelines)", (tl,))


def _fix_counts(project: Project) -> None:
    db = project.db
    with db.transaction():
        for r in db.query("SELECT id, plain FROM nodes"):
            db.execute("UPDATE nodes SET word_count = ?, char_count = ? WHERE id = ?",
                       (count_words(r["plain"]), count_chars(r["plain"]), r["id"]))


def _fix_relations(project: Project) -> None:
    with project.db.transaction():
        for r in project.relations.dangling():
            project.db.execute("DELETE FROM relations WHERE id = ?", (r["id"],))


def _fix_orphans(project: Project, orphans) -> None:
    """Recadastra arquivos órfãos na galeria (categoria “Recuperados”)."""
    import shutil
    import tempfile
    from pathlib import Path
    for path in orphans:
        try:
            sha = file_sha256(path)
            if project.db.scalar("SELECT 1 FROM media WHERE sha256 = ?", (sha,)):
                continue
            with tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / path.name
                shutil.copy2(path, copy)
                project.media.import_file(copy, category="Recuperados", title=path.stem)
            if path.exists() and not project.db.scalar("SELECT 1 FROM media WHERE rel_path = ?",
                                                       (path.relative_to(project.folder).as_posix(),)):
                path.unlink()
        except OSError:
            continue


def repair(project: Project, report: Report) -> int:
    n = 0
    for issue in report.fixable:
        try:
            issue.fix()
            n += 1
        except Exception:
            import traceback
            traceback.print_exc()
    project.notify("tree", section="manuscript")
    project.notify("tree", section="drafts")
    project.notify("categories")
    project.notify("notes")
    project.notify("timeline")
    project.notify("media")
    return n
