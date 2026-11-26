"""Fontes incluídas no programa (licença OFL)."""
from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

from ..core.paths import resource

UI_FAMILY = "Inter"
EDITOR_FAMILIES = ["Literata", "EB Garamond", "Courier Prime", "Inter"]
_loaded: list[str] = []


def load() -> list[str]:
    if _loaded:
        return _loaded
    for path in sorted(resource("fonts").glob("*.ttf")):
        fid = QFontDatabase.addApplicationFont(str(path))
        if fid >= 0:
            for fam in QFontDatabase.applicationFontFamilies(fid):
                if fam not in _loaded:
                    _loaded.append(fam)
    return _loaded


def ui_font(point_size: float = 10.0, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(UI_FAMILY)
    f.setPointSizeF(point_size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def serif_font(point_size: float = 13.0, family: str = "Literata") -> QFont:
    f = QFont(family)
    f.setPointSizeF(point_size)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def available_editor_families() -> list[str]:
    fams = list(EDITOR_FAMILIES)
    system = QFontDatabase.families()
    for preferred in ("Noto Serif", "DejaVu Serif", "Liberation Serif", "FreeSerif", "Georgia", "Noto Sans",
                      "Ubuntu", "DejaVu Sans", "Liberation Mono", "DejaVu Sans Mono"):
        if preferred in system and preferred not in fams:
            fams.append(preferred)
    return fams


def all_families() -> list[str]:
    seen = []
    for f in available_editor_families() + sorted(QFontDatabase.families()):
        if f not in seen and not QFontDatabase.isPrivateFamily(f):
            seen.append(f)
    return seen
