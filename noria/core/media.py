"""Imagens e documentos do projeto. Arquivos guardados por conteúdo (SHA-256): nunca duplicam."""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .text import fold, now_iso

if TYPE_CHECKING:
    from .project import Project

IMAGE_EXTS = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff", "svg"}
DOC_EXTS = {"pdf", "txt", "md", "doc", "docx", "odt", "rtf", "epub", "csv", "xls", "xlsx", "ods", "html", "htm",
            "mp3", "ogg", "wav", "zip"}
MEDIA_DIR = "midia"
THUMB_DIR = "miniaturas"
THUMB_SIZE = 360
DEFAULT_MEDIA_CATEGORIES = ["Personagens", "Locais", "Mapas", "Objetos", "Inspiração", "Capas", "Documentos"]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Media:
    def __init__(self, project: "Project") -> None:
        self.p = project
        self.db = project.db

    @property
    def root(self) -> Path:
        return self.p.folder / MEDIA_DIR

    def abs_path(self, media: dict[str, Any] | int) -> Path:
        m = self.get(media) if isinstance(media, int) else media
        return self.p.folder / m["rel_path"] if m else Path()

    def thumb_path(self, media: dict[str, Any] | int) -> Path | None:
        m = self.get(media) if isinstance(media, int) else media
        if not m or m["kind"] != "image":
            return None
        t = self.root / THUMB_DIR / f"{m['sha256']}.png"
        if not t.exists():
            self._make_thumb(self.abs_path(m), t)
        return t if t.exists() else None

    # ---- importação ---------------------------------------------------------
    def import_file(self, src: str | Path, category: str = "", title: str = "") -> tuple[int, bool]:
        """Importa um arquivo. Devolve (id, novo). Se o mesmo conteúdo já existe, reaproveita."""
        src = Path(src)
        if not src.is_file():
            raise FileNotFoundError(str(src))
        sha = file_sha256(src)
        existing = self.db.one("SELECT * FROM media WHERE sha256 = ?", (sha,))
        if existing:
            if existing["trashed_at"]:
                self.db.execute("UPDATE media SET trashed_at = NULL WHERE id = ?", (existing["id"],))
                self.reindex(existing["id"])
                self.p.notify("media")
            # garante que o arquivo físico existe (pode ter sido apagado por fora)
            dest = self.p.folder / existing["rel_path"]
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
            return int(existing["id"]), False
        ext = src.suffix.lower().lstrip(".") or "bin"
        kind = "image" if ext in IMAGE_EXTS else "document"
        rel = Path(MEDIA_DIR) / sha[:2] / f"{sha}.{ext}"
        dest = self.p.folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        shutil.copyfile(src, tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        os.replace(tmp, dest)
        width = height = None
        if kind == "image":
            width, height = self._image_size(dest)
            self._make_thumb(dest, self.root / THUMB_DIR / f"{sha}.png")
        with self.db.transaction():
            mid = self.db.insert("media", {
                "sha256": sha, "filename": src.name, "ext": ext, "kind": kind, "size": dest.stat().st_size,
                "width": width, "height": height, "rel_path": rel.as_posix(), "category": category,
                "title": title or src.stem, "created_at": now_iso(),
            })
            self.reindex(mid)
        self.p.touch()
        self.p.notify("media")
        return mid, True

    @staticmethod
    def _image_size(path: Path) -> tuple[int | None, int | None]:
        try:
            from PySide6.QtGui import QImageReader
            r = QImageReader(str(path))
            s = r.size()
            if s.isValid():
                return s.width(), s.height()
        except Exception:  # pragma: no cover
            pass
        return None, None

    @staticmethod
    def _make_thumb(src: Path, dest: Path) -> None:
        if not src.exists():
            return
        try:
            from PySide6.QtCore import QSize, Qt
            from PySide6.QtGui import QImageReader
            reader = QImageReader(str(src))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and (size.width() > THUMB_SIZE or size.height() > THUMB_SIZE):
                reader.setScaledSize(size.scaled(QSize(THUMB_SIZE, THUMB_SIZE), Qt.AspectRatioMode.KeepAspectRatio))
            img = reader.read()
            if img.isNull():
                return
            dest.parent.mkdir(parents=True, exist_ok=True)
            img.save(str(dest), "PNG")
        except Exception:  # pragma: no cover
            pass

    # ---- leitura ------------------------------------------------------------
    def get(self, media_id: int | None) -> dict[str, Any] | None:
        if not media_id:
            return None
        row = self.db.one("SELECT * FROM media WHERE id = ?", (media_id,))
        return dict(row) if row else None

    def list(self, category: str | None = None, kind: str | None = None, query: str = "",
             unlinked: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT m.* FROM media m WHERE m.trashed_at IS NULL"
        params: list = []
        if category is not None:
            sql += " AND m.category = ?"
            params.append(category)
        if kind:
            sql += " AND m.kind = ?"
            params.append(kind)
        if unlinked:
            sql += (" AND NOT EXISTS (SELECT 1 FROM media_links l WHERE l.media_id = m.id) "
                    "AND NOT EXISTS (SELECT 1 FROM entries e WHERE e.image_id = m.id)")
        rows = [dict(r) for r in self.db.query(sql + " ORDER BY m.created_at DESC, m.id DESC", params)]
        if query:
            q = fold(query)
            rows = [r for r in rows if q in fold(r["title"]) or q in fold(r["filename"]) or q in fold(r["description"])]
        return rows

    def categories(self) -> list[str]:
        used = [r[0] for r in self.db.query("SELECT DISTINCT category FROM media WHERE trashed_at IS NULL "
                                            "AND category != '' ORDER BY category")]
        out, seen = [], set()
        for c in DEFAULT_MEDIA_CATEGORIES + used:
            if fold(c) not in seen:
                seen.add(fold(c))
                out.append(c)
        return out

    def update(self, media_id: int, **values: Any) -> None:
        clean = {k: v for k, v in values.items() if k in ("title", "description", "category")}
        if not clean:
            return
        with self.db.transaction():
            self.db.update("media", media_id, clean)
            self.reindex(media_id)
        self.p.touch()
        self.p.notify("media")

    def reindex(self, media_id: int) -> None:
        m = self.get(media_id)
        if not m or m["trashed_at"]:
            self.p.search.remove("media", media_id)
            return
        body = "\n".join(x for x in (m["filename"], m["category"], m["description"]) if x)
        self.p.search.index("media", media_id, m["title"] or m["filename"], body)

    # ---- vínculos -----------------------------------------------------------
    def link(self, media_id: int, target_type: str, target_id: int) -> None:
        pos = float(self.db.scalar("SELECT MAX(position) FROM media_links WHERE target_type = ? AND target_id = ?",
                                   (target_type, target_id), 0)) + 1
        self.db.execute("INSERT OR IGNORE INTO media_links (media_id, target_type, target_id, position) "
                        "VALUES (?, ?, ?, ?)", (media_id, target_type, target_id, pos))
        self.p.touch()
        self.p.notify("media_links", target=(target_type, target_id), media_id=media_id)

    def unlink(self, media_id: int, target_type: str, target_id: int) -> None:
        self.db.execute("DELETE FROM media_links WHERE media_id = ? AND target_type = ? AND target_id = ?",
                        (media_id, target_type, target_id))
        if target_type == "entry":
            self.db.execute("UPDATE entries SET image_id = NULL WHERE id = ? AND image_id = ?", (target_id, media_id))
        self.p.notify("media_links", target=(target_type, target_id), media_id=media_id)

    def for_target(self, target_type: str, target_id: int) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT m.* FROM media m JOIN media_links l ON l.media_id = m.id WHERE l.target_type = ? "
            "AND l.target_id = ? AND m.trashed_at IS NULL ORDER BY l.position, l.id", (target_type, target_id))]

    def links_of(self, media_id: int) -> list[tuple[str, int]]:
        rows = self.db.query("SELECT target_type, target_id FROM media_links WHERE media_id = ?", (media_id,))
        out = [(r[0], r[1]) for r in rows]
        for r in self.db.query("SELECT id FROM entries WHERE image_id = ?", (media_id,)):
            if ("entry", r[0]) not in out:
                out.append(("entry", r[0]))
        return out

    # ---- lixeira ------------------------------------------------------------
    def trash(self, media_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE media SET trashed_at = ? WHERE id = ?", (now_iso(), media_id))
            self.p.search.remove("media", media_id)
        self.p.notify("media")
        self.p.notify("trash")

    def restore(self, media_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE media SET trashed_at = NULL WHERE id = ?", (media_id,))
            self.reindex(media_id)
        self.p.notify("media")
        self.p.notify("trash")

    def delete_permanently(self, media_id: int) -> None:
        m = self.get(media_id)
        if not m:
            return
        with self.db.transaction():
            self.db.execute("UPDATE entries SET image_id = NULL WHERE image_id = ?", (media_id,))
            self.p.search.remove("media", media_id)
            self.db.execute("DELETE FROM media WHERE id = ?", (media_id,))
            if self.p.get_meta("cover_id") == str(media_id):
                self.p.set_meta("cover_id", "")
        for path in (self.abs_path(m), self.root / THUMB_DIR / f"{m['sha256']}.png"):
            try:
                path.unlink()
            except OSError:
                pass
        self.p.notify("media")
        self.p.notify("trash")

    def trashed(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT id, title, filename, trashed_at FROM media WHERE trashed_at IS NOT NULL ORDER BY trashed_at DESC")]

    # ---- verificação --------------------------------------------------------
    def missing_files(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.query("SELECT * FROM media") if not (self.p.folder / r["rel_path"]).exists()]

    def orphan_files(self) -> list[Path]:
        known = {r["rel_path"] for r in self.db.query("SELECT rel_path FROM media")}
        out = []
        if not self.root.exists():
            return out
        for path in self.root.rglob("*"):
            if path.is_file() and THUMB_DIR not in path.parts:
                rel = path.relative_to(self.p.folder).as_posix()
                if rel not in known and not rel.endswith(".tmp"):
                    out.append(path)
        return out

    def corrupted_files(self) -> list[dict[str, Any]]:
        bad = []
        for r in self.db.query("SELECT * FROM media"):
            path = self.p.folder / r["rel_path"]
            if path.exists() and file_sha256(path) != r["sha256"]:
                bad.append(dict(r))
        return bad
