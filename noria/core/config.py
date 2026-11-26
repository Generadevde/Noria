"""Preferências do aplicativo (válidas para todos os projetos), salvas em JSON."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "theme": "dark",                 # "dark" | "light"
    "projects_dir": "",              # vazio = ~/Documentos/NÓRIA
    "recent": [],                    # [{path, name, genre, opened_at, words, cover}]
    "autosave_ms": 1000,
    "backup_keep": 30,               # backups automáticos guardados por projeto
    "backup_interval_min": 30,       # backup automático durante a escrita
    "external_backup_dir": "",       # pasta extra (pendrive, nuvem) para cópias completas
    "external_backup_keep": 10,
    "show_format_bar": True,
    "typewriter": False,
    "focus_dim": True,
    "editor_zoom": 100,
    "ui_scale": 100,
    "window": {},
    "last_export_dir": "",
    "first_run": True,
    "editor_defaults": {},           # aparência do editor usada em projetos novos
    "offer_tour": True,              # oferece o tour guiado na primeira vez
    "tutorials_done": {},
}


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (paths.config_dir() / "config.json")
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    self.data[k] = v
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # arquivo corrompido: preserva uma cópia e segue com os padrões
            try:
                self.path.replace(self.path.with_suffix(".json.corrompido"))
            except OSError:
                pass

    def save(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, key: str, default: Any = None) -> Any:
        if key in self.data:
            return self.data[key]
        return DEFAULTS.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    def projects_dir(self) -> Path:
        p = self.get("projects_dir")
        return Path(p) if p else paths.default_projects_dir()

    # ---- projetos recentes -------------------------------------------------
    def add_recent(self, info: dict[str, Any]) -> None:
        path = str(info["path"])
        items = [r for r in self.get("recent", []) if r.get("path") != path]
        items.insert(0, dict(info, path=path))
        self.set("recent", items[:20])

    def remove_recent(self, path: str) -> None:
        self.set("recent", [r for r in self.get("recent", []) if r.get("path") != str(path)])

    def recent(self) -> list[dict[str, Any]]:
        return [r for r in self.get("recent", []) if isinstance(r, dict) and r.get("path")]
