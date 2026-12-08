"""Projeto literário: uma pasta independente com banco de dados, mídia e backups."""
from __future__ import annotations

import copy
import json
import os
import socket
import time
from pathlib import Path
from typing import Any, Callable

from .. import __version__
from .db import Database, DatabaseError
from .encyclopedia import Encyclopedia
from .manuscript import KIND_ICONS, KIND_LABELS, Manuscript
from .media import MEDIA_DIR, Media
from .notes import NOTE_TYPE_ICONS, NOTE_TYPE_LABELS, Notes
from .relations import Relations
from .revisions import Revisions
from .search import SearchIndex
from .stats import Stats
from .text import now_iso, safe_filename
from .timeline import Timeline, format_date

DB_FILE = "projeto.noria"
LOCK_FILE = ".noria.lock"
BACKUP_DIR = "backups"

GENRES = ["Fantasia", "Ficção científica", "Romance", "Suspense", "Mistério", "Terror", "Drama", "Aventura",
          "Ficção histórica", "Distopia", "Literatura infantojuvenil", "Contos", "Poesia", "Não ficção", "Outro"]

PROJECT_DEFAULTS: dict[str, Any] = {
    "editor": {
        "font": "Literata",
        "size": 13,              # pt
        "line_height": 165,      # %
        "indent": 1.6,           # recuo da primeira linha, em em
        "paragraph_spacing": 4,  # px após cada parágrafo
        "width": 720,            # largura da página/coluna de texto (px)
        "margin_top": 36,        # margem superior (px)
        "margin_side": 40,       # margem lateral mínima (px)
        "align": "left",         # left | justify
        "text_color": "",        # vazio = cor do tema
        "bg_color": "",          # vazio = cor do tema
        "page_mode": False,      # True: página destacada sobre fundo (estilo folha)
    },
    "separator": "* * *",
    "daily_goal": 1000,
    "project_goal": 0,
    "deadline": "",
    "author": "",
    "language": "pt-BR",
    "export": {},
    "last_ref": None,
    "expanded": {},
}


class ProjectError(Exception):
    pass


class ProjectLockedError(ProjectError):
    pass


def is_project_dir(path: Path) -> bool:
    return (Path(path) / DB_FILE).is_file()


def resolve_project_path(path: str | Path) -> Path:
    p = Path(path).expanduser()
    if p.is_file() and p.name == DB_FILE:
        p = p.parent
    return p


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Project:
    def __init__(self, folder: Path, db: Database) -> None:
        self.folder = Path(folder)
        self.db = db
        self.listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self.unclean_shutdown = False
        self._last_touch = 0.0
        self._settings_cache: dict[str, Any] | None = None
        self.revisions = Revisions(self)
        self.search = SearchIndex(self)
        self.stats = Stats(self)
        self.manuscript = Manuscript(self)
        self.encyclopedia = Encyclopedia(self)
        self.relations = Relations(self)
        self.notes = Notes(self)
        self.timeline = Timeline(self)
        self.media = Media(self)
        self.closed = False

    # ---- ciclo de vida ------------------------------------------------------
    @classmethod
    def create(cls, parent_dir: str | Path, name: str, genre: str = "", description: str = "",
               template: str = "book", author: str = "", editor: dict[str, Any] | None = None) -> "Project":
        parent_dir = Path(parent_dir).expanduser()
        parent_dir.mkdir(parents=True, exist_ok=True)
        base = safe_filename(name, "Projeto")
        folder = parent_dir / base
        n = 2
        while folder.exists():
            folder = parent_dir / f"{base} ({n})"
            n += 1
        folder.mkdir(parents=True)
        (folder / MEDIA_DIR).mkdir()
        (folder / BACKUP_DIR).mkdir()
        db = Database(folder / DB_FILE)
        db.migrate()
        now = now_iso()
        with db.transaction():
            for key, value in {"name": name.strip() or "Projeto sem nome", "genre": genre, "description": description,
                               "created_at": now, "modified_at": now, "app_version": __version__,
                               "cover_id": "", "image_id": ""}.items():
                db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))
        project = cls(folder, db)
        project._write_lock()
        if author:
            project.set_setting("author", author)
        if editor:
            merged = dict(PROJECT_DEFAULTS["editor"])
            merged.update({k: v for k, v in editor.items() if k in merged})
            project.set_setting("editor", merged)
        project.encyclopedia.ensure_builtin()
        project.timeline.ensure_default()
        if template == "book":
            book = project.manuscript.create("book", None, name.strip() or "Livro 1")
            project.manuscript.create("chapter", book, "Capítulo 1")
        elif template == "series":
            for i in (1, 2, 3):
                book = project.manuscript.create("book", None, f"Livro {i}")
                project.manuscript.create("chapter", book, "Capítulo 1")
        elif template == "stories":
            project.manuscript.create("folder", None, "Contos", section="drafts")
        return project

    @classmethod
    def open(cls, path: str | Path, force: bool = False) -> "Project":
        folder = resolve_project_path(path)
        if not is_project_dir(folder):
            raise ProjectError(f"Nenhum projeto do NÓRIA encontrado em:\n{folder}")
        lock = folder / LOCK_FILE
        unclean = False
        if lock.exists():
            info = {}
            try:
                info = json.loads(lock.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            same_host = info.get("host") == socket.gethostname()
            pid = int(info.get("pid", 0) or 0)
            if same_host and pid != os.getpid() and _pid_alive(pid) and not force:
                raise ProjectLockedError("Este projeto já está aberto em outra janela do NÓRIA.")
            unclean = True
        try:
            db = Database(folder / DB_FILE)
            db.migrate()
        except DatabaseError:
            raise
        except Exception as exc:
            raise ProjectError(f"Não foi possível abrir o projeto: {exc}") from exc
        project = cls(folder, db)
        project.unclean_shutdown = unclean
        project._write_lock()
        project.encyclopedia.ensure_builtin()
        (folder / MEDIA_DIR).mkdir(exist_ok=True)
        (folder / BACKUP_DIR).mkdir(exist_ok=True)
        if project.search.count() == 0 and project.db.scalar("SELECT COUNT(*) FROM nodes", default=0):
            project.search.rebuild()
        return project

    def _write_lock(self) -> None:
        data = {"pid": os.getpid(), "host": socket.gethostname(), "opened_at": now_iso(), "version": __version__}
        try:
            (self.folder / LOCK_FILE).write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass

    def close(self) -> None:
        if self.closed:
            return
        try:
            self.revisions.snapshot_pending()
        except Exception:
            pass
        self.set_meta("modified_at", now_iso())
        self.db.close()
        try:
            (self.folder / LOCK_FILE).unlink()
        except OSError:
            pass
        self.closed = True

    # ---- eventos ------------------------------------------------------------
    def notify(self, topic: str, **data: Any) -> None:
        for fn in list(self.listeners):
            try:
                fn(topic, data)
            except Exception:  # um ouvinte com defeito não pode impedir a gravação
                import traceback
                traceback.print_exc()

    def touch(self) -> None:
        t = time.monotonic()
        if t - self._last_touch > 20:
            self._last_touch = t
            self.set_meta("modified_at", now_iso())

    # ---- metadados e configurações ----------------------------------------
    def get_meta(self, key: str, default: str = "") -> str:
        v = self.db.scalar("SELECT value FROM meta WHERE key = ?", (key,))
        return default if v is None else str(v)

    def set_meta(self, key: str, value: Any) -> None:
        self.db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = "
                        "excluded.value", (key, "" if value is None else str(value)))

    @property
    def name(self) -> str:
        return self.get_meta("name", self.folder.name)

    def info(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "genre": self.get_meta("genre"),
            "description": self.get_meta("description"),
            "created_at": self.get_meta("created_at"),
            "modified_at": self.get_meta("modified_at"),
            "cover_id": int(self.get_meta("cover_id") or 0) or None,
            "image_id": int(self.get_meta("image_id") or 0) or None,
        }

    def update_info(self, **values: Any) -> None:
        for k in ("name", "genre", "description", "cover_id", "image_id"):
            if k in values:
                v = values[k]
                self.set_meta(k, "" if v is None else v)
        self.set_meta("modified_at", now_iso())
        self.notify("project")

    def settings(self) -> dict[str, Any]:
        if self._settings_cache is None:
            stored = {}
            try:
                stored = json.loads(self.get_meta("settings", "{}") or "{}")
            except ValueError:
                stored = {}
            merged = copy.deepcopy(PROJECT_DEFAULTS)
            for k, v in stored.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
            self._settings_cache = merged
        return self._settings_cache

    def setting(self, key: str, default: Any = None) -> Any:
        return self.settings().get(key, default)

    def set_setting(self, key: str, value: Any) -> None:
        s = self.settings()
        s[key] = value
        self.set_meta("settings", json.dumps(s, ensure_ascii=False))
        if key not in ("last_ref", "expanded", "export", "desk_pos", "reading_pos"):
            self.notify("settings", key=key)

    # ---- itens genéricos ----------------------------------------------------
    def item_info(self, item_type: str, item_id: int) -> dict[str, Any] | None:
        """Título, ícone e descrição curta de qualquer item (para relações, buscas e links)."""
        if item_type == "node":
            n = self.db.one("SELECT kind, title FROM nodes WHERE id = ?", (item_id,))
            if not n:
                return None
            return {"title": n["title"], "icon": KIND_ICONS.get(n["kind"], "file"),
                    "subtitle": KIND_LABELS.get(n["kind"], ""), "active": self.manuscript.is_active(item_id),
                    "kind": n["kind"]}
        if item_type == "entry":
            e = self.db.one("SELECT e.name, c.name AS cat, c.icon, c.color FROM entries e JOIN categories c "
                            "ON c.id = e.category_id WHERE e.id = ?", (item_id,))
            if not e:
                return None
            return {"title": e["name"], "icon": e["icon"], "subtitle": e["cat"], "color": e["color"],
                    "active": self.encyclopedia.is_active(item_id)}
        if item_type == "note":
            n = self.db.one("SELECT title, note_type, kind FROM notes WHERE id = ?", (item_id,))
            if not n:
                return None
            return {"title": n["title"], "icon": NOTE_TYPE_ICONS.get(n["note_type"], "sticky-note"),
                    "subtitle": "Nota · " + NOTE_TYPE_LABELS.get(n["note_type"], ""),
                    "active": self.notes.is_active(item_id) and n["kind"] == "note"}
        if item_type == "event":
            ev = self.db.one("SELECT title, year, month, day, date_label FROM events WHERE id = ?", (item_id,))
            if not ev:
                return None
            return {"title": ev["title"], "icon": "milestone",
                    "subtitle": "Evento · " + format_date(ev["year"], ev["month"], ev["day"], ev["date_label"]),
                    "active": self.timeline.is_active(item_id)}
        if item_type == "media":
            m = self.media.get(item_id)
            if not m:
                return None
            return {"title": m["title"] or m["filename"], "icon": "image" if m["kind"] == "image" else "file",
                    "subtitle": "Imagem" if m["kind"] == "image" else "Arquivo", "active": not m["trashed_at"]}
        return None

    def item_exists(self, item_type: str, item_id: int) -> bool:
        table = {"node": "nodes", "entry": "entries", "note": "notes", "event": "events", "media": "media"}.get(item_type)
        if not table:
            return False
        return bool(self.db.scalar(f"SELECT 1 FROM {table} WHERE id = ?", (item_id,)))

    def forget_item(self, item_type: str, item_id: int) -> None:
        """Remove rastros de um item excluído definitivamente (relações, índice, versões, vínculos)."""
        self.relations.delete_for(item_type, item_id)
        self.search.remove(item_type, item_id)
        if item_type in ("node", "note"):
            self.revisions.delete_for(item_type, item_id)
        self.db.execute("DELETE FROM media_links WHERE target_type = ? AND target_id = ?", (item_type, item_id))

    # ---- estatísticas gerais -----------------------------------------------
    def overview(self) -> dict[str, Any]:
        flat = self.manuscript.flat("manuscript")
        drafts = self.manuscript.flat("drafts")
        return {
            "words": sum(n.word_count for n in flat),
            "draft_words": sum(n.word_count for n in drafts),
            "books": sum(1 for n in flat if n.kind == "book"),
            "chapters": sum(1 for n in flat if n.kind == "chapter"),
            "scenes": sum(1 for n in flat if n.kind == "scene"),
            "entries": len(self.encyclopedia.entries()),
            "characters": len(self.encyclopedia.entries(
                (self.encyclopedia.category_by_key("characters") or {}).get("id", -1))),
            "notes": len(self.notes.all_active()),
            "events": len(self.timeline.events()),
            "media": len(self.media.list()),
            "today": self.stats.today(),
        }

    def recently_edited(self, limit: int = 8) -> list[dict[str, Any]]:
        rows = []
        for r in self.db.query("SELECT 'node' AS t, id, title, updated_at, kind FROM nodes WHERE trashed_at IS NULL "
                               "AND kind != 'book' ORDER BY updated_at DESC LIMIT ?", (limit,)):
            rows.append(dict(r))
        for r in self.db.query("SELECT 'entry' AS t, id, name AS title, updated_at, '' AS kind FROM entries WHERE "
                               "trashed_at IS NULL ORDER BY updated_at DESC LIMIT ?", (limit,)):
            rows.append(dict(r))
        for r in self.db.query("SELECT 'note' AS t, id, title, updated_at, kind FROM notes WHERE trashed_at IS NULL "
                               "AND kind = 'note' ORDER BY updated_at DESC LIMIT ?", (limit,)):
            rows.append(dict(r))
        rows.sort(key=lambda r: r["updated_at"], reverse=True)
        out = []
        for r in rows:
            info = self.item_info(r["t"], r["id"])
            if info and info["active"]:
                out.append({"type": r["t"], "id": r["id"], "title": info["title"], "icon": info["icon"],
                            "subtitle": info["subtitle"], "updated_at": r["updated_at"]})
            if len(out) >= limit:
                break
        return out

    def trash_items(self) -> list[dict[str, Any]]:
        items = []
        for r in self.manuscript.trashed():
            items.append({"type": "node", "id": r["id"], "title": r["title"], "trashed_at": r["trashed_at"],
                          "label": KIND_LABELS.get(r["kind"], ""), "icon": KIND_ICONS.get(r["kind"], "file")})
        for r in self.encyclopedia.trashed():
            items.append({"type": r["type"], "id": r["id"], "title": r["title"], "trashed_at": r["trashed_at"],
                          "label": "Categoria" if r["type"] == "category" else f"Registro · {r['category']}",
                          "icon": "folder" if r["type"] == "category" else "user"})
        for r in self.notes.trashed():
            items.append({"type": "note", "id": r["id"], "title": r["title"], "trashed_at": r["trashed_at"],
                          "label": "Pasta de notas" if r["kind"] == "folder" else "Nota",
                          "icon": "folder" if r["kind"] == "folder" else NOTE_TYPE_ICONS.get(r["note_type"], "sticky-note")})
        for r in self.timeline.trashed():
            items.append({"type": r["type"], "id": r["id"], "title": r["title"], "trashed_at": r["trashed_at"],
                          "label": "Linha temporal" if r["type"] == "timeline" else "Acontecimento",
                          "icon": "calendar-range" if r["type"] == "timeline" else "milestone"})
        for r in self.media.trashed():
            items.append({"type": "media", "id": r["id"], "title": r["title"] or r["filename"],
                          "trashed_at": r["trashed_at"], "label": "Imagem ou arquivo", "icon": "image"})
        items.sort(key=lambda x: x["trashed_at"] or "", reverse=True)
        return items

    def restore_item(self, item_type: str, item_id: int) -> None:
        {"node": self.manuscript.restore, "entry": self.encyclopedia.restore,
         "category": self.encyclopedia.restore_category, "note": self.notes.restore, "event": self.timeline.restore,
         "timeline": self.timeline.restore_timeline, "media": self.media.restore}[item_type](item_id)

    def delete_item(self, item_type: str, item_id: int) -> None:
        {"node": self.manuscript.delete_permanently, "entry": self.encyclopedia.delete_permanently,
         "category": self.encyclopedia.delete_category_permanently, "note": self.notes.delete_permanently,
         "event": self.timeline.delete_permanently, "timeline": self.timeline.delete_timeline_permanently,
         "media": self.media.delete_permanently}[item_type](item_id)

    def empty_trash(self) -> int:
        items = self.trash_items()
        for it in items:
            try:
                self.delete_item(it["type"], it["id"])
            except Exception:
                pass
        return len(items)

    @property
    def backup_dir(self) -> Path:
        d = self.folder / BACKUP_DIR
        d.mkdir(exist_ok=True)
        return d
