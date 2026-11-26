"""Caminhos do aplicativo (padrão XDG no Linux, AppData no Windows)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RESOURCES = Path(__file__).resolve().parent.parent / "resources"


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / default


def config_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = _xdg("XDG_CONFIG_HOME", ".config")
    path = base / "noria"
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = _xdg("XDG_DATA_HOME", ".local/share")
    path = base / "noria"
    path.mkdir(parents=True, exist_ok=True)
    return path


def documents_dir() -> Path:
    if not sys.platform.startswith("win"):
        try:
            out = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=2)
            p = Path(out.stdout.strip())
            if out.returncode == 0 and p.is_dir() and p != Path.home():
                return p
        except (OSError, subprocess.SubprocessError):
            pass
    for name in ("Documentos", "Documents"):
        p = Path.home() / name
        if p.is_dir():
            return p
    return Path.home()


def default_projects_dir() -> Path:
    return documents_dir() / "NÓRIA"


def resource(*parts: str) -> Path:
    return RESOURCES.joinpath(*parts)
