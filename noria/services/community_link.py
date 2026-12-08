"""Ligação entre um projeto e a comunidade simulada: adesão explícita, caminho do banco e sincronização."""
from __future__ import annotations

from pathlib import Path

from ..core.project import Project
from . import publication as pub

COMMUNITY_FILE = "comunidade.noria"
COMMUNITY_DIR = "Comunidade NÓRIA"


def community_path(config) -> Path:
    saved = config.get("community_path") or ""
    if saved:
        return Path(saved)
    return config.projects_dir() / COMMUNITY_DIR / COMMUNITY_FILE


def exists(config) -> bool:
    return community_path(config).is_file()


def open_store(config):
    from ..community.store import CommunityStore
    path = community_path(config)
    store = CommunityStore(path)
    config.set("community_path", str(path))
    return store


def project_enabled(p: Project) -> bool:
    return bool((p.setting("vivo") or {}).get("community"))


def set_project_enabled(p: Project, on: bool) -> None:
    data = dict(p.setting("vivo") or {})
    data["community"] = bool(on)
    p.set_setting("vivo", data)


def sync(p: Project, config, store=None) -> tuple[int, int]:
    """Entrega à comunidade as publicações pendentes deste projeto (se ele participa)."""
    if not project_enabled(p) or not pub.has_schema(p):
        return 0, 0
    own = store is None
    store = store or open_store(config)
    try:
        return pub.reconcile(p, store)
    finally:
        if own:
            store.close()


def backup(store, config, keep: int = 10) -> Path:
    """Cópia consistente do banco da comunidade (API de backup do SQLite, inclui o WAL)."""
    import time
    folder = Path(store.path).parent / "backups"
    dest = folder / f"comunidade-{time.strftime('%Y-%m-%d_%H-%M-%S')}.noria"
    store.backup_to(dest)
    olds = sorted(folder.glob("comunidade-*.noria"), reverse=True)
    for old in olds[keep:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest
