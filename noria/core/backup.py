"""Backups automáticos, cópia completa, exportação/importação de projetos e restauração."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from .. import __version__
from .project import BACKUP_DIR, DB_FILE, LOCK_FILE, Project, ProjectError
from .media import MEDIA_DIR, THUMB_DIR
from .text import safe_filename

if TYPE_CHECKING:
    pass

MANIFEST = "noria-manifest.json"
ARCHIVE_SUFFIX = ".zip"


@dataclass
class BackupInfo:
    path: Path
    created: datetime
    reason: str
    size: int
    full: bool


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def _manifest(project: Project, full: bool, reason: str) -> dict:
    return {
        "app": "NÓRIA", "app_version": __version__, "format": 1, "full": full, "reason": reason,
        "name": project.name, "created": datetime.now().isoformat(timespec="seconds"),
        "schema": project.db.user_version(),
    }


def _snapshot_db(project: Project, dest: Path) -> None:
    project.db.backup_to(dest)
    conn = sqlite3.connect(str(dest))
    try:
        ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()
    if ok != "ok":
        raise ProjectError("A cópia do banco falhou na verificação de integridade.")


# ---- backup automático (só o banco: textos, fichas, notas…) -------------------
def auto_backup(project: Project, reason: str = "auto", keep: int = 30) -> Path:
    folder = project.backup_dir
    final = folder / f"{_stamp()}_{reason}{ARCHIVE_SUFFIX}"
    with tempfile.TemporaryDirectory(prefix="noria-bkp-") as tmp:
        db_copy = Path(tmp) / DB_FILE
        _snapshot_db(project, db_copy)
        part = final.with_suffix(".part")
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr(MANIFEST, json.dumps(_manifest(project, False, reason), ensure_ascii=False, indent=2))
            zf.write(db_copy, DB_FILE)
        os.replace(part, final)
    prune_backups(folder, keep)
    return final


def prune_backups(folder: Path, keep: int) -> None:
    items = sorted(folder.glob(f"*{ARCHIVE_SUFFIX}"), key=lambda p: p.name, reverse=True)
    for old in items[max(1, keep):]:
        try:
            old.unlink()
        except OSError:
            pass
    for part in folder.glob("*.part"):
        try:
            part.unlink()
        except OSError:
            pass


def list_backups(project_folder: Path) -> list[BackupInfo]:
    out = []
    folder = Path(project_folder) / BACKUP_DIR
    if not folder.exists():
        return out
    for p in folder.glob(f"*{ARCHIVE_SUFFIX}"):
        info = read_manifest(p)
        if info is None:
            continue
        try:
            created = datetime.fromisoformat(info.get("created", ""))
        except ValueError:
            created = datetime.fromtimestamp(p.stat().st_mtime)
        out.append(BackupInfo(p, created, info.get("reason", ""), p.stat().st_size, bool(info.get("full"))))
    out.sort(key=lambda b: b.created, reverse=True)
    return out


def read_manifest(path: Path) -> dict | None:
    try:
        with zipfile.ZipFile(path) as zf:
            return json.loads(zf.read(MANIFEST).decode("utf-8"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return None


# ---- cópia completa (banco + imagens e arquivos) ------------------------------
def export_archive(project: Project, dest: Path, reason: str = "completo",
                   progress: Callable[[int, int], None] | None = None) -> Path:
    dest = Path(dest)
    if dest.suffix.lower() != ARCHIVE_SUFFIX:
        dest = dest.with_name(dest.name + ARCHIVE_SUFFIX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    media_files = []
    root = project.folder / MEDIA_DIR
    if root.exists():
        for p in root.rglob("*"):
            if p.is_file() and THUMB_DIR not in p.parts and not p.name.endswith(".tmp"):
                media_files.append(p)
    total = len(media_files) + 1
    with tempfile.TemporaryDirectory(prefix="noria-exp-") as tmp:
        db_copy = Path(tmp) / DB_FILE
        _snapshot_db(project, db_copy)
        part = dest.with_name(dest.name + ".part")
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr(MANIFEST, json.dumps(_manifest(project, True, reason), ensure_ascii=False, indent=2))
            zf.write(db_copy, DB_FILE)
            if progress:
                progress(1, total)
            for i, p in enumerate(media_files, start=2):
                rel = p.relative_to(project.folder).as_posix()
                # imagens já são comprimidas: armazena sem recompressão
                ctype = zipfile.ZIP_STORED if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".gif",
                                                                   ".zip", ".mp3", ".ogg") else zipfile.ZIP_DEFLATED
                zf.write(p, rel, compress_type=ctype)
                if progress:
                    progress(i, total)
        # confere o arquivo gerado antes de substituir
        with zipfile.ZipFile(part) as zf:
            bad = zf.testzip()
            if bad:
                raise ProjectError(f"Falha ao gravar o arquivo de backup ({bad}).")
        os.replace(part, dest)
    return dest


def external_backup(project: Project, folder: Path, keep: int = 10) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = safe_filename(project.name, "Projeto")
    dest = folder / f"{name}_{_stamp()}{ARCHIVE_SUFFIX}"
    export_archive(project, dest, reason="externo")
    mine = sorted(folder.glob(f"{name}_*{ARCHIVE_SUFFIX}"), key=lambda p: p.name, reverse=True)
    for old in mine[max(1, keep):]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def last_external_backup(folder: Path, project_name: str) -> datetime | None:
    folder = Path(folder)
    if not folder.is_dir():
        return None
    name = safe_filename(project_name, "Projeto")
    items = sorted(folder.glob(f"{name}_*{ARCHIVE_SUFFIX}"), key=lambda p: p.name, reverse=True)
    for p in items:
        try:
            return datetime.fromtimestamp(p.stat().st_mtime)
        except OSError:
            continue
    return None


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = []
    for m in zf.infolist():
        name = m.filename
        if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
            raise ProjectError("Arquivo de projeto inválido (caminho inseguro).")
        members.append(m)
    return members


def import_archive(archive: Path, parent_dir: Path, name: str | None = None) -> Path:
    """Cria um projeto novo a partir de uma cópia completa (ou de um backup automático)."""
    archive = Path(archive)
    info = read_manifest(archive)
    if info is None:
        raise ProjectError("Este arquivo não é um projeto ou backup do NÓRIA.")
    parent_dir = Path(parent_dir)
    parent_dir.mkdir(parents=True, exist_ok=True)
    base = safe_filename(name or info.get("name") or archive.stem, "Projeto importado")
    folder = parent_dir / base
    n = 2
    while folder.exists():
        folder = parent_dir / f"{base} ({n})"
        n += 1
    tmp_folder = parent_dir / f".{folder.name}.importando"
    if tmp_folder.exists():
        shutil.rmtree(tmp_folder, ignore_errors=True)
    tmp_folder.mkdir()
    try:
        with zipfile.ZipFile(archive) as zf:
            members = _safe_members(zf)
            for m in members:
                if m.filename == MANIFEST:
                    continue
                zf.extract(m, tmp_folder)
        db_path = tmp_folder / DB_FILE
        if not db_path.exists():
            raise ProjectError("O arquivo não contém o banco de dados do projeto.")
        conn = sqlite3.connect(str(db_path))
        try:
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            conn.close()
        if ok != "ok":
            raise ProjectError("O banco de dados dentro do arquivo está danificado.")
        (tmp_folder / MEDIA_DIR).mkdir(exist_ok=True)
        (tmp_folder / BACKUP_DIR).mkdir(exist_ok=True)
        os.replace(tmp_folder, folder)
    except Exception:
        shutil.rmtree(tmp_folder, ignore_errors=True)
        raise
    if name:
        p = Project.open(folder)
        p.update_info(name=name)
        p.close()
    return folder


def restore_backup(project_folder: Path, backup: Path) -> Path:
    """Substitui o banco do projeto (fechado) pelo de um backup. Guarda o atual antes."""
    project_folder = Path(project_folder)
    if (project_folder / LOCK_FILE).exists():
        lock_owner_alive = False
        try:
            data = json.loads((project_folder / LOCK_FILE).read_text(encoding="utf-8"))
            lock_owner_alive = int(data.get("pid", 0)) == os.getpid()
        except (OSError, ValueError):
            pass
        if lock_owner_alive:
            raise ProjectError("Feche o projeto antes de restaurar um backup.")
    info = read_manifest(backup)
    if info is None:
        raise ProjectError("Backup inválido.")
    db_path = project_folder / DB_FILE
    safety = project_folder / BACKUP_DIR / f"{_stamp()}_antes-de-restaurar{ARCHIVE_SUFFIX}"
    safety.parent.mkdir(exist_ok=True)
    if db_path.exists():
        with zipfile.ZipFile(safety, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST, json.dumps({"app": "NÓRIA", "app_version": __version__, "format": 1,
                                              "full": False, "reason": "antes-de-restaurar",
                                              "name": project_folder.name,
                                              "created": datetime.now().isoformat(timespec="seconds")}))
            zf.write(db_path, DB_FILE)
    with tempfile.TemporaryDirectory(prefix="noria-rst-") as tmp:
        with zipfile.ZipFile(backup) as zf:
            _safe_members(zf)
            zf.extract(DB_FILE, tmp)
            if info.get("full"):
                for m in zf.infolist():
                    if m.filename.startswith(MEDIA_DIR + "/") and not (project_folder / m.filename).exists():
                        zf.extract(m, project_folder)
        new_db = Path(tmp) / DB_FILE
        conn = sqlite3.connect(str(new_db))
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ProjectError("O banco dentro do backup está danificado.")
        finally:
            conn.close()
        for suffix in ("-wal", "-shm"):
            try:
                (project_folder / (DB_FILE + suffix)).unlink()
            except OSError:
                pass
        shutil.copyfile(new_db, db_path.with_suffix(".restaurando"))
        os.replace(db_path.with_suffix(".restaurando"), db_path)
    return safety
