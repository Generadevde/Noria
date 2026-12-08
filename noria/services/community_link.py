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
        restored = store.meta("restaurada_em", "")
        if restored and p.setting("comunidade_reenvio") != restored:
            # a comunidade voltou a uma cópia antiga: reenvia o que foi publicado depois dela (sem duplicar)
            pub.redeliver_all(p, store)
            p.set_setting("comunidade_reenvio", restored)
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


def list_backups(config) -> list[dict]:
    """Cópias da comunidade (automáticas, manuais, antes de atualizar e antes de restaurar), da mais nova à mais velha."""
    import sqlite3
    folder = community_path(config).parent / "backups"
    out = []
    for f in folder.glob("*.noria"):
        info = {"path": f, "name": f.name, "size": f.stat().st_size, "mtime": f.stat().st_mtime, "readers": None,
                "ok": False}
        try:
            con = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
            try:
                info["readers"] = con.execute("SELECT COUNT(*) FROM readers").fetchone()[0]
                info["version"] = con.execute("PRAGMA user_version").fetchone()[0]
                info["ok"] = True
            finally:
                con.close()
        except sqlite3.Error:
            pass
        out.append(info)
    return sorted(out, key=lambda d: -d["mtime"])


def restore(config, backup: Path) -> Path:
    """Troca a comunidade atual pela cópia escolhida. A comunidade atual é guardada antes (nada se perde).
    A comunidade precisa estar FECHADA (nenhum CommunityStore aberto). Devolve o caminho da cópia de segurança."""
    import shutil
    import sqlite3
    import time
    from ..community.store import SCHEMA_VERSION
    backup = Path(backup)
    con = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("a cópia escolhida está danificada")
        v = con.execute("PRAGMA user_version").fetchone()[0]
        con.execute("SELECT COUNT(*) FROM readers").fetchone()
    except sqlite3.Error as exc:
        raise ValueError(f"isso não parece uma comunidade do NÓRIA ({exc})") from exc
    finally:
        con.close()
    if v > SCHEMA_VERSION:
        raise ValueError("a cópia foi feita por uma versão mais nova do NÓRIA")
    path = community_path(config)
    safety = path.parent / "backups" / f"seguranca-antes-de-restaurar-{time.strftime('%Y-%m-%d_%H-%M-%S')}.noria"
    if path.exists():
        cur = sqlite3.connect(str(path))
        try:
            safety.parent.mkdir(parents=True, exist_ok=True)
            out = sqlite3.connect(str(safety))
            try:
                cur.backup(out)
            finally:
                out.close()
        finally:
            cur.close()
    tmp = path.with_suffix(".restaurando")
    shutil.copy2(backup, tmp)
    for extra in (path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        if extra.exists():
            extra.unlink()
    tmp.replace(path)
    from ..community.store import CommunityStore
    from ..core.text import now_iso
    st = CommunityStore(path)  # atualiza o formato se a cópia for antiga e marca a restauração
    try:
        st.set_meta("restaurada_em", now_iso())
    finally:
        st.close()
    return safety
