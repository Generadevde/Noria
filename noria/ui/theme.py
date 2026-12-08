"""Identidade visual centralizada: temas, ambientes (escrita, comunidade, leitura), densidade, escala e QSS.

Nenhuma tela deve espalhar cores fixas: tudo sai daqui. Cada *ambiente* tem o seu tema:

* **escrita** — o programa inteiro (biblioteca particular: carvão e bronze por padrão);
* **comunidade** — a rede social literária (azul profundo e violeta por padrão), aplicada só na árvore da
  comunidade com ``theme.style_env(widget, "comunidade")``;
* **leitura** — a página do livro (papel, sépia, noturno ou claro), usada pelo modo leitura e pela leitura social.

As preferências ficam em ``config["aparencia"]``. Os nomes antigos ``dark``/``light`` continuam aceitos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPalette
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from ..core.paths import config_dir, resource

ENVIRONMENTS = ("escrita", "comunidade")


def _rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.2f})"


def _mix(a: str, b: str, t: float) -> str:
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def _palette(*, dark: bool, bg: str, surface: str, accent: str, text: str, muted: str, label: str, title_font: str,
             bar: str | None = None, hover: str | None = None, link: str | None = None, accent_text: str | None = None,
             danger: str = "", success: str = "", info: str = "", warning: str = "", description: str = "") -> dict:
    """Monta a paleta completa a partir de poucas cores (as mesmas regras para todos os temas)."""
    lift = "#ffffff" if dark else "#000000"
    bar = bar or _mix(bg, "#000000" if dark else "#000000", 0.25 if dark else 0.05)
    hover = hover or _mix(surface, lift, 0.07 if dark else 0.05)
    p = {
        "dark": dark, "label": label, "description": description, "title_font": title_font,
        "bg0": bar, "bg1": bg, "bg2": _mix(bg, surface, 0.35), "bg3": surface, "bg4": hover,
        "border": _mix(surface, lift, 0.13 if dark else 0.12), "border_soft": _mix(surface, lift, 0.07 if dark else 0.07),
        "text": text, "text2": _mix(text, muted, 0.45), "muted": muted, "faint": _mix(muted, bg, 0.4),
        "accent": accent, "accent_hover": QColor(accent).lighter(112).name() if dark else QColor(accent).darker(112).name(),
        "accent_text": accent_text or ("#1a140b" if QColor(accent).lightnessF() > 0.55 else "#ffffff"),
        "accent_soft": _rgba(accent, 0.13), "accent_soft2": _rgba(accent, 0.24),
        "selection": _mix(surface, accent, 0.38), "selection_text": text,
        "danger": danger or ("#e0766a" if dark else "#b84a3e"), "success": success or ("#86c27f" if dark else "#3f8a46"),
        "info": info or ("#78a6dc" if dark else "#3b6fa8"), "warning": warning or ("#e3b75a" if dark else "#a87a17"),
        "editor_bg": _mix(bg, surface, 0.35), "editor_text": _mix(text, muted, 0.08), "editor_muted": _mix(muted, bg, 0.2),
        "scroll": _mix(surface, lift, 0.18), "scroll_hover": _mix(surface, lift, 0.28),
        "shadow": "rgba(0, 0, 0, 0.45)" if dark else "rgba(60, 45, 20, 0.18)",
        "link": link or accent, "card": surface, "card_hover": _mix(surface, accent, 0.07),
    }
    return p


THEMES: dict[str, dict[str, Any]] = {
    "literario": _palette(dark=True, bg="#171513", surface="#24211E", accent="#C9A46C", text="#EDE5D8",
                          muted="#938A7E", bar="#110f0d", link="#d6b47f", title_font="Literata",
                          label="Literário", description="Carvão e bronze: uma biblioteca particular, silenciosa."),
    "nebulosa": _palette(dark=True, bg="#0D111B", surface="#171E2E", accent="#9673E6", text="#E7ECF5",
                         muted="#8792a8", bar="#0a0d15", hover="#263147", link="#b7a2f5", accent_text="#ffffff",
                         success="#4fbf8f", danger="#ef6f7a", info="#5aa9e6", warning="#e6b450", title_font="Inter",
                         label="Nebulosa", description="Azul profundo e violeta: a rede social literária."),
    "biblioteca": _palette(dark=False, bg="#ecdfc8", surface="#fbf5e9", accent="#8a5a2b", text="#3b2a1e",
                           muted="#846b52", bar="#e2d2b6", link="#7b4a1f", accent_text="#fff8ec", title_font="Literata",
                           label="Biblioteca clássica", description="Papel, madeira e tons quentes."),
    "noturno": _palette(dark=True, bg="#121214", surface="#1e1e21", accent="#a3b1c6", text="#e6e6e6",
                        muted="#8a8a8f", bar="#0c0c0d", link="#a9c1e0", accent_text="#101114", title_font="Inter",
                        label="Noturno", description="Escuro neutro e minimalista."),
    "luz": _palette(dark=False, bg="#f3f4f6", surface="#ffffff", accent="#a3682a", text="#1f2328", muted="#6b7280",
                    bar="#e9ebee", link="#8c5821", accent_text="#ffffff", title_font="Literata",
                    label="Luz", description="Branco suave e superfícies claras."),
    "sepia": _palette(dark=False, bg="#eee0c2", surface="#f9f1df", accent="#9a5b2a", text="#43341f", muted="#86704f",
                      bar="#e4d3b0", link="#8a4f22", accent_text="#fff8ea", title_font="Literata",
                      label="Sépia", description="Inspirado em livros antigos."),
}
THEME_ORDER = ["literario", "nebulosa", "biblioteca", "noturno", "luz", "sepia", "personalizado"]
ALIASES = {"dark": "literario", "light": "luz", "escuro": "literario", "claro": "luz"}

# Página do livro (modo leitura e leitura social)
READING_THEMES: dict[str, dict[str, str]] = {
    "papel": {"label": "Papel", "page": "#fbf7ef", "text": "#2a241c", "muted": "#8a7f70", "accent": "#9a6a32",
              "rule": "#e6ddcc", "mark": "rgba(154, 106, 50, 0.16)", "dark": ""},
    "sepia": {"label": "Sépia", "page": "#f3e7cf", "text": "#3e301d", "muted": "#8a7556", "accent": "#94592a",
              "rule": "#e0cfae", "mark": "rgba(148, 89, 42, 0.18)", "dark": ""},
    "noturno": {"label": "Noturno", "page": "#16181d", "text": "#d8d3c8", "muted": "#8b8a86", "accent": "#c9a46c",
                "rule": "#2a2d33", "mark": "rgba(201, 164, 108, 0.18)", "dark": "1"},
    "claro": {"label": "Claro", "page": "#ffffff", "text": "#1d1d1f", "muted": "#7b7b80", "accent": "#7d5bd0",
              "rule": "#ececf0", "mark": "rgba(125, 91, 208, 0.13)", "dark": ""},
}
DENSITY = {"compacta": 0.78, "confortavel": 1.0, "espacosa": 1.25}
DEFAULT_APPEARANCE: dict[str, Any] = {
    "escrita": "literario", "comunidade": "nebulosa", "leitura": "papel", "densidade": "confortavel", "escala": 100,
    "fonte_interface": "Inter", "fonte_titulos": "", "fonte_leitura": "Literata", "tamanho_leitura": 13.5,
    "largura_leitura": 680,
    "personalizado": {"base": "literario", "destaque": "#C9A46C", "fundo": "#171513", "superficie": "#24211E",
                      "texto": "#EDE5D8"},
}
LABEL_COLORS = ["#d9a35b", "#e0766a", "#86c27f", "#78a6dc", "#a98bd6", "#5fb3a6", "#d98bb0", "#9a978f"]
# Cores para avatares, capas e categorias (variadas, legíveis nos temas claros e escuros)
HUES = ["#c9a46c", "#5fb3a6", "#8fb36a", "#c9806b", "#9673e6", "#6f9fd8", "#d98bb0", "#b8a05a", "#e08a5b",
        "#4fa3c7", "#a3b86a", "#c77fd1"]


def custom_palette(spec: dict[str, str]) -> dict[str, Any]:
    base = THEMES.get(spec.get("base", "literario"), THEMES["literario"])
    bg = spec.get("fundo") or base["bg1"]
    dark = QColor(bg).lightnessF() < 0.5
    return _palette(dark=dark, bg=bg, surface=spec.get("superficie") or base["bg3"],
                    accent=spec.get("destaque") or base["accent"], text=spec.get("texto") or base["text"],
                    muted=_mix(spec.get("texto") or base["text"], bg, 0.45), title_font=base["title_font"],
                    label="Personalizado", description="Suas cores.")


class Theme(QObject):
    """Estado visual atual. ``theme.p`` é a paleta do ambiente de escrita (o programa inteiro)."""
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.appearance: dict[str, Any] = dict(DEFAULT_APPEARANCE)
        self.name = "literario"
        self.p: dict[str, Any] = dict(THEMES["literario"])
        self.version = 0
        self._qss_cache: dict[str, str] = {}

    # ---- leitura de cores ---------------------------------------------------------------------
    @staticmethod
    def to_qcolor(value: str) -> QColor:
        if value.startswith("rgba"):
            nums = [float(x) for x in value[value.index("(") + 1: value.index(")")].split(",")]
            c = QColor(int(nums[0]), int(nums[1]), int(nums[2]))
            c.setAlphaF(nums[3])
            return c
        return QColor(value)

    def color(self, key: str, env: str = "escrita") -> QColor:
        pal = self.env(env)
        return self.to_qcolor(str(pal.get(key, key)))

    def __getitem__(self, key: str) -> str:
        return self.p[key]

    @property
    def dark(self) -> bool:
        return bool(self.p.get("dark"))

    def resolve(self, name: str) -> str:
        name = ALIASES.get(name, name)
        return name if name in THEMES or name == "personalizado" else "literario"

    def palette_of(self, name: str) -> dict[str, Any]:
        name = self.resolve(name)
        if name == "personalizado":
            return custom_palette(self.appearance.get("personalizado") or {})
        return THEMES[name]

    def env(self, env: str) -> dict[str, Any]:
        if env == "escrita":
            return self.p
        return self.palette_of(self.appearance.get(env, DEFAULT_APPEARANCE.get(env, "literario")))

    def reading(self) -> dict[str, str]:
        return READING_THEMES.get(self.appearance.get("leitura", "papel"), READING_THEMES["papel"])

    def density(self) -> float:
        return DENSITY.get(self.appearance.get("densidade", "confortavel"), 1.0)

    def scale(self) -> float:
        return max(0.8, min(1.5, float(self.appearance.get("escala", 100) or 100) / 100))

    def fonts(self, env: str = "escrita") -> dict[str, str]:
        pal = self.env(env)
        title = pal.get("title_font", "Literata")
        if env == "escrita" and self.appearance.get("fonte_titulos"):
            title = self.appearance["fonte_titulos"]
        return {"ui": self.appearance.get("fonte_interface") or "Inter", "title": title,
                "read": self.appearance.get("fonte_leitura") or "Literata"}

    # ---- aplicação --------------------------------------------------------------------------
    def configure(self, appearance: dict[str, Any] | None) -> None:
        """Aplica as preferências de aparência (todas as telas abertas se atualizam)."""
        merged = dict(DEFAULT_APPEARANCE)
        for k, v in (appearance or {}).items():
            merged[k] = v
        merged["escrita"] = self.resolve(str(merged.get("escrita", "literario")))
        merged["comunidade"] = self.resolve(str(merged.get("comunidade", "nebulosa")))
        self.appearance = merged
        self._apply()

    def apply(self, name: str) -> None:
        """Compatível com a versão anterior: troca o tema do ambiente de escrita."""
        self.appearance = dict(self.appearance)
        self.appearance["escrita"] = self.resolve(name)
        self._apply()

    def _apply(self) -> None:
        self.name = self.appearance["escrita"]
        self.p = dict(self.palette_of(self.name))
        self.version += 1
        self._qss_cache.clear()
        app = QApplication.instance()
        if app is None:
            return
        f = QFont(self.fonts()["ui"])
        f.setPointSizeF(10 * self.scale())
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        app.setFont(f)
        app.setPalette(qpalette(self.p))
        app.setStyleSheet(self.qss("escrita"))
        self.changed.emit()

    def qss(self, env: str) -> str:
        if env not in self._qss_cache:
            pal = self.env(env)
            self._qss_cache[env] = build_qss(pal, _make_assets(pal, f"{env}-{self.resolve(self.appearance.get(env, ''))}"),
                                             self.density(), self.scale(), self.fonts(env))
        return self._qss_cache[env]

    def style_env(self, widget: QWidget, env: str) -> None:
        """Dá a uma árvore de widgets a identidade de um ambiente (ex.: a comunidade inteira)."""
        widget.setProperty("env", env)
        if env == "escrita":
            widget.setStyleSheet("")
            widget.setPalette(qpalette(self.p))
            return
        widget.setPalette(qpalette(self.env(env)))
        widget.setStyleSheet(self.qss(env))


theme = Theme()


def appearance_from(config) -> dict[str, Any]:
    """Preferências de aparência salvas (ou convertidas do tema antigo “dark”/“light”)."""
    ap = config.get("aparencia")
    if isinstance(ap, dict) and ap:
        return ap
    return {"escrita": ALIASES.get(str(config.get("theme", "dark")), "literario")}


def env_of(widget: QWidget | None) -> str:
    """Ambiente visual de um widget (procura nos pais); padrão: escrita."""
    w = widget
    while w is not None:
        e = w.property("env")
        if e:
            return str(e)
        w = w.parentWidget()
    return "escrita"


def pal_of(widget: QWidget | None) -> dict[str, Any]:
    return theme.env(env_of(widget))


def qpalette(p: dict[str, Any]) -> QPalette:
    pal = QPalette()

    def c(key: str) -> QColor:
        return Theme.to_qcolor(str(p[key]))
    pal.setColor(QPalette.ColorRole.Window, c("bg1"))
    pal.setColor(QPalette.ColorRole.WindowText, c("text"))
    pal.setColor(QPalette.ColorRole.Base, c("bg3"))
    pal.setColor(QPalette.ColorRole.AlternateBase, c("bg2"))
    pal.setColor(QPalette.ColorRole.Text, c("text"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, c("faint"))
    pal.setColor(QPalette.ColorRole.Button, c("bg3"))
    pal.setColor(QPalette.ColorRole.ButtonText, c("text"))
    pal.setColor(QPalette.ColorRole.Highlight, c("selection"))
    pal.setColor(QPalette.ColorRole.HighlightedText, c("selection_text"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, c("bg3"))
    pal.setColor(QPalette.ColorRole.ToolTipText, c("text"))
    pal.setColor(QPalette.ColorRole.Link, c("link"))
    pal.setColor(QPalette.ColorRole.BrightText, c("accent"))
    pal.setColor(QPalette.ColorRole.Mid, c("border"))
    pal.setColor(QPalette.ColorRole.Dark, c("bg0"))
    pal.setColor(QPalette.ColorRole.Light, c("bg4"))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, c("faint"))
    return pal


def _qpalette(t: Theme) -> QPalette:  # compatibilidade
    return qpalette(t.p)


def _render_svg(name: str, color: str, size: int, dest: Path) -> None:
    path = resource("icons", f"{name}.svg")
    data = path.read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(data.encode("utf-8"))
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, size, size))
    p.end()
    img.save(str(dest))


def _make_assets(p: dict[str, Any], key: str) -> dict[str, str]:
    """Imagens usadas pela folha de estilos (setas, marcas de seleção), uma pasta por paleta."""
    folder = config_dir() / "cache" / f"tema-{key}-{abs(hash((p['text'], p['accent'], p['muted']))) % 10**8}"
    folder.mkdir(parents=True, exist_ok=True)
    specs = {
        "branch_closed": ("chevron-right", p["muted"]), "branch_open": ("chevron-down", p["muted"]),
        "arrow_down": ("chevron-down", p["text2"]), "arrow_up": ("chevron-up", p["text2"]),
        "check": ("check", p["accent_text"]), "check_dark": ("check", p["text"]), "more": ("ellipsis", p["text2"]),
    }
    out = {}
    for name, (icon, color) in specs.items():
        dest = folder / f"{name}.png"
        if not dest.exists():
            try:
                _render_svg(icon, color, 32, dest)
            except Exception:  # noqa: BLE001
                pass
        out[name] = dest.as_posix()
    return out


def build_qss(p: dict[str, Any], a: dict[str, str], k: float = 1.0, s: float = 1.0,
              fonts: dict[str, str] | None = None) -> str:
    """Folha de estilos. ``k`` = densidade (espaçamentos), ``s`` = escala das fontes."""
    fonts = fonts or {"ui": "Inter", "title": p.get("title_font", "Literata"), "read": "Literata"}

    def px(v: float) -> int:
        return max(1, round(v * k))

    def pt(v: float) -> str:
        return f"{v * s:.1f}pt"
    title = fonts["title"]
    return f"""
* {{ outline: none; }}
QWidget {{ color: {p['text']}; }}
QMainWindow, QDialog {{ background: {p['bg1']}; }}
QWidget#Workspace, QWidget#StartScreen {{ background: {p['bg2']}; }}
QWidget#ActivityBar, QWidget#NavBar {{ background: {p['bg0']}; border-right: 1px solid {p['border_soft']}; }}
QWidget[panel="side"] {{ background: {p['bg1']}; }}
QWidget[panel="center"] {{ background: {p['bg2']}; }}
QWidget[panel="page"] {{ background: {p['bg1']}; }}
QWidget[panel="transparent"] {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QToolTip {{ background: {p['bg3']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 5px 8px;
           border-radius: 6px; }}

QMenuBar {{ background: {p['bg0']}; color: {p['text2']}; border-bottom: 1px solid {p['border_soft']};
           padding: 1px 4px; }}
QMenuBar::item {{ background: transparent; padding: 5px 10px; border-radius: 5px; }}
QMenuBar::item:selected {{ background: {p['bg4']}; color: {p['text']}; }}
QMenu {{ background: {p['bg3']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: {px(6)}px 26px {px(6)}px 12px; border-radius: 5px; color: {p['text']}; }}
QMenu::item:selected {{ background: {p['accent_soft2']}; }}
QMenu::item:disabled {{ color: {p['faint']}; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 5px 8px; }}
QMenu::icon {{ padding-left: 6px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}
QMenu::indicator:checked {{ image: url({a['check_dark']}); }}

QLabel {{ background: transparent; }}
QLabel[role="muted"] {{ color: {p['muted']}; }}
QLabel[role="faint"] {{ color: {p['faint']}; }}
QLabel[role="section"] {{ color: {p['muted']}; font-size: {pt(8)}; font-weight: 600; letter-spacing: 1px; }}
QLabel[role="panel-title"] {{ color: {p['text']}; font-size: {pt(10.5)}; font-weight: 600; }}
QLabel[role="display"] {{ font-family: "{title}"; font-size: {pt(26)}; color: {p['text']}; }}
QLabel[role="h1"] {{ font-family: "{title}"; font-size: {pt(22)}; color: {p['text']}; }}
QLabel[role="h2"] {{ font-family: "{title}"; font-size: {pt(16)}; color: {p['text']}; }}
QLabel[role="h3"] {{ font-size: {pt(11)}; font-weight: 600; color: {p['text']}; }}
QLabel[role="title"] {{ font-size: {pt(11.5)}; font-weight: 600; color: {p['text']}; }}
QLabel[role="body"] {{ font-size: {pt(10.5)}; color: {p['text']}; }}
QLabel[role="meme"] {{ font-size: {pt(13)}; font-weight: 700; color: {p['text']}; }}
QLabel[role="small"] {{ font-size: {pt(9)}; color: {p['muted']}; }}
QLabel[role="accent"] {{ color: {p['accent']}; }}
QLabel[role="stat"] {{ font-family: "{title}"; font-size: {pt(20)}; color: {p['text']}; }}
QLabel[role="chip"] {{ background: {p['accent_soft']}; color: {p['accent']}; border-radius: 9px; padding: 2px 9px;
                      font-size: {pt(8.5)}; font-weight: 600; }}
QLabel[tone="neutral"] {{ background: {p['bg4']}; color: {p['text2']}; }}
QLabel[tone="info"] {{ background: {_rgba(p['info'], 0.15)}; color: {p['info']}; }}
QLabel[tone="success"] {{ background: {_rgba(p['success'], 0.15)}; color: {p['success']}; }}
QLabel[tone="warning"] {{ background: {_rgba(p['warning'], 0.16)}; color: {p['warning']}; }}
QLabel[tone="danger"] {{ background: {_rgba(p['danger'], 0.15)}; color: {p['danger']}; }}
QLabel[role="danger"] {{ color: {p['danger']}; }}
QLabel[role="success"] {{ color: {p['success']}; }}
QLabel[role="quote"] {{ color: {p['text2']}; border-left: 3px solid {p['accent']}; padding: 4px 10px;
                       background: {p['accent_soft']}; border-radius: 4px; }}
QLabel a {{ color: {p['link']}; }}

QPushButton {{ background: {p['bg3']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 8px;
              padding: {px(6)}px {px(14)}px; min-height: 18px; }}
QPushButton:hover {{ background: {p['bg4']}; border-color: {p['faint']}; }}
QPushButton:pressed {{ background: {p['border']}; }}
QPushButton:disabled {{ color: {p['faint']}; background: {p['bg2']}; border-color: {p['border_soft']}; }}
QPushButton:focus {{ border-color: {p['accent']}; }}
QPushButton[kind="primary"] {{ background: {p['accent']}; color: {p['accent_text']}; border: 1px solid {p['accent']};
                              font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {p['accent_hover']}; border-color: {p['accent_hover']}; }}
QPushButton[kind="primary"]:disabled {{ background: {p['bg4']}; color: {p['faint']}; border-color: {p['bg4']}; }}
QPushButton[kind="ghost"] {{ background: transparent; border: 1px solid transparent; color: {p['text2']}; }}
QPushButton[kind="ghost"]:hover {{ background: {p['bg4']}; color: {p['text']}; }}
QPushButton[kind="soft"] {{ background: {p['accent_soft']}; border: 1px solid transparent; color: {p['accent']};
                           font-weight: 600; }}
QPushButton[kind="soft"]:hover {{ background: {p['accent_soft2']}; }}
QPushButton[kind="danger"] {{ background: transparent; color: {p['danger']}; border: 1px solid {p['border']}; }}
QPushButton[kind="danger"]:hover {{ background: {p['bg4']}; border-color: {p['danger']}; }}
QPushButton[kind="danger"]:disabled, QPushButton[kind="ghost"]:disabled {{ color: {p['faint']};
    border-color: {p['border_soft']}; background: transparent; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {p['link']}; padding: 2px 4px;
                           text-align: left; }}
QPushButton[kind="link"]:hover {{ color: {p['accent_hover']}; text-decoration: underline; }}
QPushButton[kind="big"] {{ text-align: left; padding: {px(12)}px {px(16)}px; border-radius: 10px; font-size: {pt(10.5)}; }}
QPushButton[kind="big"]:hover {{ border-color: {p['accent']}; }}
QPushButton[kind="nav"] {{ background: transparent; border: 1px solid transparent; border-radius: 9px;
    padding: {px(7)}px {px(10)}px; margin: 1px 8px; text-align: left; color: {p['text2']}; font-size: {pt(10)}; }}
QPushButton[kind="nav"]:hover {{ background: {p['bg4']}; color: {p['text']}; border-color: transparent; }}
QPushButton[kind="nav"]:checked {{ background: {p['accent_soft2']}; color: {p['text']}; font-weight: 600; }}
QPushButton[kind="nav"][compact="true"] {{ text-align: center; padding: {px(9)}px 0; margin: 1px 7px; }}
QPushButton[kind="navsub"] {{ background: transparent; border: 1px solid transparent; border-radius: 8px;
    padding: {px(6)}px {px(10)}px; margin: 0 6px; text-align: left; color: {p['text2']}; }}
QPushButton[kind="navsub"]:hover {{ background: {p['bg4']}; color: {p['text']}; }}
QPushButton[kind="navsub"]:checked {{ background: {p['accent_soft2']}; color: {p['text']}; font-weight: 600; }}
QPushButton[kind="navgroup"] {{ background: transparent; border: none; color: {p['muted']}; font-size: {pt(8)};
    font-weight: 700; letter-spacing: 1px; padding: {px(9)}px 10px 3px 16px; text-align: left; min-height: 12px; }}
QPushButton[kind="navgroup"]:hover {{ color: {p['text']}; }}
QPushButton[kind="pill"] {{ border-radius: 14px; padding: {px(4)}px {px(12)}px; background: {p['bg3']}; }}
QPushButton[kind="pill"]:checked {{ background: {p['accent_soft2']}; color: {p['accent']}; border-color: {p['accent']}; }}

QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 4px;
              color: {p['text2']}; }}
QToolButton:hover {{ background: {p['bg4']}; color: {p['text']}; }}
QToolButton:pressed {{ background: {p['border']}; }}
QToolButton:checked {{ background: {p['accent_soft2']}; color: {p['accent']}; }}
QToolButton:disabled {{ color: {p['faint']}; }}
QToolButton[popupMode="1"], QToolButton[popupMode="2"] {{ padding-right: 4px; }}
QToolButton::menu-indicator {{ image: none; width: 0px; }}
QToolBar {{ background: transparent; border: none; }}
QToolBar QToolButton {{ padding: 4px; margin: 0 1px; }}
QToolButton#qt_toolbar_ext_button {{ qproperty-icon: url({a['more']}); border-radius: 6px; }}
QToolBar::separator {{ background: {p['border']}; width: 1px; margin: 6px 4px; }}
QToolButton[kind="activity"] {{ border-radius: 9px; padding: 9px; margin: 2px 6px; }}
QToolButton[kind="activity"]:checked {{ background: {p['accent_soft2']}; }}
QToolButton[kind="nav"] {{ border-radius: 8px; padding: {px(7)}px {px(10)}px; margin: 1px 8px; text-align: left;
                          color: {p['text2']}; font-size: {pt(10)}; }}
QToolButton[kind="nav"]:hover {{ background: {p['bg4']}; color: {p['text']}; }}
QToolButton[kind="nav"]:checked {{ background: {p['accent_soft2']}; color: {p['text']}; font-weight: 600; }}
QToolButton[kind="navsub"] {{ border-radius: 7px; padding: {px(5)}px {px(10)}px; margin: 0 6px; text-align: left;
                             color: {p['text2']}; }}
QToolButton[kind="navsub"]:hover {{ background: {p['bg4']}; color: {p['text']}; }}
QToolButton[kind="navsub"]:checked {{ background: {p['accent_soft2']}; color: {p['text']}; font-weight: 600; }}
QToolButton[kind="navgroup"] {{ color: {p['muted']}; font-size: {pt(8)}; font-weight: 700; letter-spacing: 1px;
                               padding: {px(8)}px 10px 3px 14px; text-align: left; }}
QToolButton[kind="navgroup"]:hover {{ background: transparent; color: {p['text']}; }}
QToolButton[kind="text"] {{ padding: 4px 9px; }}
QToolButton[kind="chip"] {{ border: 1px solid {p['border']}; border-radius: 11px; padding: 3px 10px;
                           font-size: {pt(8.5)}; }}
QToolButton[kind="chip"]:checked {{ border-color: {p['accent']}; background: {p['accent_soft']}; }}
QToolButton[kind="action"] {{ color: {p['muted']}; padding: 3px 8px; border-radius: 12px; font-size: {pt(9)}; }}
QToolButton[kind="action"]:hover {{ color: {p['text']}; background: {p['bg4']}; }}
QToolButton[kind="action"]:checked {{ color: {p['accent']}; background: {p['accent_soft']}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background: {p['bg3']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 8px;
    selection-background-color: {p['selection']}; selection-color: {p['selection_text']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{ padding: {px(5)}px {px(8)}px; min-height: 18px; }}
QPlainTextEdit, QTextEdit {{ padding: 4px; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {p['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {p['faint']}; background: {p['bg2']}; }}
QLineEdit[kind="title"] {{ background: transparent; border: none; border-radius: 0; padding: 0;
                          font-family: "{title}"; font-size: {pt(22)}; color: {p['text']}; min-height: 44px; }}
QLineEdit[kind="title-small"] {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
                                padding: 2px 4px; font-size: {pt(12)}; font-weight: 600; }}
QLineEdit[kind="title-small"]:hover {{ border-color: {p['border']}; }}
QLineEdit[kind="title-small"]:focus {{ border-color: {p['accent']}; background: {p['bg3']}; }}
QLineEdit[kind="search"] {{ border-radius: 16px; padding: {px(5)}px 12px; background: {p['bg3']}; }}
QLineEdit[kind="flat"], QPlainTextEdit[kind="flat"] {{ background: transparent; border: 1px solid transparent; }}
QLineEdit[kind="flat"]:hover, QPlainTextEdit[kind="flat"]:hover {{ border-color: {p['border_soft']}; }}
QLineEdit[kind="flat"]:focus, QPlainTextEdit[kind="flat"]:focus {{ border-color: {p['accent']};
                                                                   background: {p['bg3']}; }}
QPlainTextEdit[kind="field"] {{ background: {p['bg3']}; }}
QPlainTextEdit[kind="composer"] {{ background: {p['bg2']}; border-radius: 10px; padding: 8px; }}

QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({a['arrow_down']}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {p['bg3']}; border: 1px solid {p['border']}; border-radius: 6px;
                              selection-background-color: {p['accent_soft2']}; selection-color: {p['text']};
                              padding: 4px; outline: none; }}
QComboBox[kind="flat"] {{ background: transparent; border: 1px solid transparent; }}
QComboBox[kind="flat"]:hover {{ border-color: {p['border']}; background: {p['bg3']}; }}

QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 18px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 18px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({a['arrow_up']}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({a['arrow_down']}); width: 10px; height: 10px; }}

QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 15px; height: 15px; border: 1px solid {p['faint']};
    background: {p['bg3']}; }}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {p['accent']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url({a['check']}); }}
QRadioButton::indicator:checked {{ background: {p['accent']}; border: 4px solid {p['bg3']};
    outline: 1px solid {p['accent']}; }}

QTreeView, QListView, QTableView {{ background: transparent; border: none; color: {p['text']};
    selection-background-color: transparent; show-decoration-selected: 1; }}
QTreeView::item, QListView::item {{ padding: {px(4)}px 2px; border: none; }}
QTreeView::item:hover, QListView::item:hover {{ background: {p['bg4']}; }}
QTreeView::item:selected, QListView::item:selected {{ background: {p['accent_soft2']}; color: {p['text']}; }}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:hover {{ background: {p['bg4']}; }}
QTreeView::branch:selected {{ background: {p['accent_soft2']}; }}
QTreeView::branch:has-children:closed {{ image: url({a['branch_closed']}); }}
QTreeView::branch:has-children:open {{ image: url({a['branch_open']}); }}
QListView[kind="cards"]::item, QListView[kind="cards"]::item:hover, QListView[kind="cards"]::item:selected {{
    background: transparent; }}
QHeaderView::section {{ background: {p['bg1']}; color: {p['muted']}; border: none;
    border-bottom: 1px solid {p['border']}; padding: 5px 8px; font-weight: 600; }}
QTableView {{ gridline-color: {p['border_soft']}; }}
QTableView::item:selected {{ background: {p['accent_soft2']}; color: {p['text']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['scroll']}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:horizontal {{ background: {p['scroll']}; border-radius: 3px; min-width: 30px; margin: 2px 0; }}
QScrollBar::handle:hover {{ background: {p['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QSplitter::handle {{ background: {p['border_soft']}; }}
QSplitter::handle:hover {{ background: {p['accent']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {p['muted']}; padding: {px(7)}px {px(14)}px; border: none;
    border-bottom: 2px solid transparent; margin-right: 4px; }}
QTabBar::tab:hover {{ color: {p['text']}; }}
QTabBar::tab:selected {{ color: {p['text']}; border-bottom: 2px solid {p['accent']}; }}

QProgressBar {{ background: {p['bg4']}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px;
    text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: 3px; }}
QProgressBar[state="done"]::chunk {{ background: {p['success']}; }}

QSlider::groove:horizontal {{ height: 4px; background: {p['bg4']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {p['text']}; width: 14px; height: 14px; margin: -6px 0;
    border-radius: 7px; }}

QGroupBox {{ border: 1px solid {p['border']}; border-radius: 8px; margin-top: 14px; padding: 12px 10px 10px 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {p['muted']}; }}

QFrame[card="true"] {{ background: {p['bg3']}; border: 1px solid {p['border']}; border-radius: 10px; }}
QFrame[card="soft"] {{ background: {p['bg1']}; border: 1px solid {p['border_soft']}; border-radius: 10px; }}
QFrame[card="social"] {{ background: {p['card']}; border: 1px solid {p['border_soft']}; border-radius: 14px; }}
QFrame[card="social"][clickable="true"]:hover {{ background: {p['card_hover']}; border-color: {p['border']}; }}
QFrame[card="hero"] {{ background: {p['bg3']}; border: 1px solid {p['border']}; border-radius: 16px; }}
QFrame[card="flat"] {{ background: transparent; border: none; }}
QFrame[card="row"] {{ background: transparent; border: 1px solid transparent; border-radius: 9px; }}
QFrame[card="row"][clickable="true"]:hover {{ background: {p['bg4']}; }}
QFrame[card="tile"] {{ background: {p['bg3']}; border: 1px solid {p['border_soft']}; border-radius: 12px; }}
QFrame[card="tile"][clickable="true"]:hover {{ border-color: {p['accent']}; background: {p['card_hover']}; }}
QFrame[card="accent"] {{ background: {p['accent_soft']}; border: 1px solid {p['accent_soft2']}; border-radius: 12px; }}
QFrame[line="h"] {{ background: {p['border_soft']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame[line="v"] {{ background: {p['border']}; max-width: 1px; min-width: 1px; border: none; }}
QWidget#BottomBar {{ background: {p['bg0']}; border-top: 1px solid {p['border_soft']}; }}
QWidget#BottomBar QLabel {{ color: {p['muted']}; font-size: {pt(8.5)}; }}
QWidget#BottomBar QToolButton {{ font-size: {pt(8.5)}; color: {p['muted']}; padding: 1px 6px; }}
QWidget#FormatBar {{ background: {p['bg2']}; border-bottom: 1px solid {p['border_soft']}; }}
QWidget#FindBar {{ background: {p['bg1']}; border-top: 1px solid {p['border']}; }}
QWidget#Header {{ background: {p['bg2']}; border-bottom: 1px solid {p['border_soft']}; }}
QWidget#TopBar {{ background: {p['bg0']}; border-bottom: 1px solid {p['border_soft']}; }}
QWidget#SideNav {{ background: {p['bg1']}; border-right: 1px solid {p['border_soft']}; }}
QWidget#Drawer {{ background: {p['bg1']}; border-left: 1px solid {p['border']}; }}
QWidget#PanelHeader {{ background: transparent; }}
QWidget#FocusOverlay {{ background: transparent; }}
QWidget#FocusOverlay QLabel {{ color: {p['editor_muted']}; }}

QTextEdit#Editor {{ background: {p['editor_bg']}; color: {p['editor_text']}; border: none; border-radius: 0;
    padding: 0; selection-background-color: {p['selection']}; selection-color: {p['selection_text']}; }}
QTextEdit[kind="notes"] {{ background: {p['bg2']}; color: {p['editor_text']}; border: 1px solid {p['border_soft']};
    border-radius: 8px; padding: 6px; }}
QTextEdit[kind="notes"]:focus {{ border-color: {p['accent']}; }}
QTextBrowser[kind="page"] {{ border: none; background: transparent; }}

QMessageBox QLabel {{ min-width: 260px; }}
QDialog QLabel[role="hint"] {{ color: {p['muted']}; font-size: {pt(8.5)}; }}
QLabel[role="hint"] {{ color: {p['muted']}; font-size: {pt(8.5)}; }}
"""
