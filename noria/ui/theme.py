"""Identidade visual: paletas escura e clara, folha de estilos (QSS) e cores de apoio."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPalette
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from ..core.paths import config_dir, resource

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg0": "#101216", "bg1": "#15181d", "bg2": "#1a1d23", "bg3": "#21252c", "bg4": "#292e36",
        "border": "#2b3038", "border_soft": "#22262d",
        "text": "#e8e3d8", "text2": "#bdb8ad", "muted": "#8c897f", "faint": "#5f5d58",
        "accent": "#d9a35b", "accent_hover": "#e7b676", "accent_text": "#1b150b",
        "accent_soft": "rgba(217, 163, 91, 0.13)", "accent_soft2": "rgba(217, 163, 91, 0.22)",
        "selection": "#4a3d29", "selection_text": "#f3ede2",
        "danger": "#e0766a", "success": "#86c27f", "info": "#78a6dc", "warning": "#e3b75a",
        "editor_bg": "#1a1d23", "editor_text": "#e4ded1", "editor_muted": "#77746c",
        "scroll": "#3a3f48", "scroll_hover": "#4b515c", "shadow": "rgba(0, 0, 0, 0.45)",
        "link": "#7cc7bb",
    },
    "light": {
        "bg0": "#e6e1d6", "bg1": "#efebe3", "bg2": "#f8f6f1", "bg3": "#ffffff", "bg4": "#e8e3d8",
        "border": "#d6cfc1", "border_soft": "#e3ddd1",
        "text": "#2a2824", "text2": "#4c4943", "muted": "#7a756b", "faint": "#aaa497",
        "accent": "#a5661f", "accent_hover": "#8f5718", "accent_text": "#ffffff",
        "accent_soft": "rgba(165, 102, 31, 0.11)", "accent_soft2": "rgba(165, 102, 31, 0.2)",
        "selection": "#ecd9b8", "selection_text": "#2a2824",
        "danger": "#b84a3e", "success": "#3f8a46", "info": "#3b6fa8", "warning": "#a87a17",
        "editor_bg": "#fbfaf6", "editor_text": "#2b2925", "editor_muted": "#9c968a",
        "scroll": "#cdc6b8", "scroll_hover": "#b9b1a1", "shadow": "rgba(60, 45, 20, 0.18)",
        "link": "#2f7d72",
    },
}

LABEL_COLORS = ["#d9a35b", "#e0766a", "#86c27f", "#78a6dc", "#a98bd6", "#5fb3a6", "#d98bb0", "#9a978f"]


class Theme(QObject):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.name = "dark"
        self.p = dict(PALETTES["dark"])
        self.version = 0

    def color(self, key: str) -> QColor:
        value = self.p.get(key, key)
        if value.startswith("rgba"):
            nums = [float(x) for x in value[value.index("(") + 1: value.index(")")].split(",")]
            c = QColor(int(nums[0]), int(nums[1]), int(nums[2]))
            c.setAlphaF(nums[3])
            return c
        return QColor(value)

    def __getitem__(self, key: str) -> str:
        return self.p[key]

    @property
    def dark(self) -> bool:
        return self.name == "dark"

    def apply(self, name: str) -> None:
        self.name = name if name in PALETTES else "dark"
        self.p = dict(PALETTES[self.name])
        self.version += 1
        app = QApplication.instance()
        if app is None:
            return
        assets = _make_assets(self)
        app.setPalette(_qpalette(self))
        app.setStyleSheet(build_qss(self.p, assets))
        self.changed.emit()


theme = Theme()


def _qpalette(t: Theme) -> QPalette:
    pal = QPalette()
    c = t.color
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


def _make_assets(t: Theme) -> dict[str, str]:
    """Imagens usadas pela folha de estilos (setas, marcas de seleção)."""
    folder = config_dir() / "cache" / f"theme-{t.name}"
    folder.mkdir(parents=True, exist_ok=True)
    dpr = 2
    specs = {
        "branch_closed": ("chevron-right", t["muted"]),
        "branch_open": ("chevron-down", t["muted"]),
        "arrow_down": ("chevron-down", t["text2"]),
        "arrow_up": ("chevron-up", t["text2"]),
        "check": ("check", t["accent_text"]),
        "check_dark": ("check", t["text"]),
        "more": ("ellipsis", t["text2"]),
    }
    out = {}
    for key, (icon, color) in specs.items():
        dest = folder / f"{key}.png"
        try:
            _render_svg(icon, color, 16 * dpr, dest)
        except Exception:
            pass
        out[key] = dest.as_posix()
    return out


def build_qss(p: dict[str, str], a: dict[str, str]) -> str:
    return f"""
* {{ outline: none; }}
QWidget {{ color: {p['text']}; }}
QMainWindow, QDialog {{ background: {p['bg1']}; }}
QWidget#Workspace, QWidget#StartScreen {{ background: {p['bg2']}; }}
QWidget#ActivityBar {{ background: {p['bg0']}; border-right: 1px solid {p['border_soft']}; }}
QWidget[panel="side"] {{ background: {p['bg1']}; }}
QWidget[panel="center"] {{ background: {p['bg2']}; }}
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
QMenu::item {{ padding: 6px 26px 6px 12px; border-radius: 5px; color: {p['text']}; }}
QMenu::item:selected {{ background: {p['accent_soft2']}; }}
QMenu::item:disabled {{ color: {p['faint']}; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 5px 8px; }}
QMenu::icon {{ padding-left: 6px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}
QMenu::indicator:checked {{ image: url({a['check_dark']}); }}

QLabel {{ background: transparent; }}
QLabel[role="muted"] {{ color: {p['muted']}; }}
QLabel[role="faint"] {{ color: {p['faint']}; }}
QLabel[role="section"] {{ color: {p['muted']}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }}
QLabel[role="panel-title"] {{ color: {p['text']}; font-size: 10.5pt; font-weight: 600; }}
QLabel[role="h1"] {{ font-family: "Literata"; font-size: 24pt; color: {p['text']}; }}
QLabel[role="h2"] {{ font-family: "Literata"; font-size: 16pt; color: {p['text']}; }}
QLabel[role="h3"] {{ font-size: 11pt; font-weight: 600; color: {p['text']}; }}
QLabel[role="accent"] {{ color: {p['accent']}; }}
QLabel[role="stat"] {{ font-family: "Literata"; font-size: 20pt; color: {p['text']}; }}
QLabel[role="chip"] {{ background: {p['accent_soft']}; color: {p['accent']}; border-radius: 9px; padding: 2px 9px;
                      font-size: 8.5pt; font-weight: 600; }}
QLabel[role="danger"] {{ color: {p['danger']}; }}
QLabel[role="success"] {{ color: {p['success']}; }}
QLabel a {{ color: {p['link']}; }}

QPushButton {{ background: {p['bg3']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 7px;
              padding: 6px 14px; min-height: 18px; }}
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
QPushButton[kind="danger"] {{ background: transparent; color: {p['danger']}; border: 1px solid {p['border']}; }}
QPushButton[kind="danger"]:hover {{ background: {p['bg4']}; border-color: {p['danger']}; }}
QPushButton[kind="danger"]:disabled, QPushButton[kind="ghost"]:disabled {{ color: {p['faint']};
    border-color: {p['border_soft']}; background: transparent; }}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {p['accent']}; padding: 2px 4px;
                           text-align: left; }}
QPushButton[kind="link"]:hover {{ color: {p['accent_hover']}; text-decoration: underline; }}
QPushButton[kind="big"] {{ text-align: left; padding: 12px 16px; border-radius: 10px; font-size: 10.5pt; }}
QPushButton[kind="big"]:hover {{ border-color: {p['accent']}; }}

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
QToolButton[kind="text"] {{ padding: 4px 9px; }}
QToolButton[kind="chip"] {{ border: 1px solid {p['border']}; border-radius: 11px; padding: 3px 10px;
                           font-size: 8.5pt; }}
QToolButton[kind="chip"]:checked {{ border-color: {p['accent']}; background: {p['accent_soft']}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background: {p['bg3']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 7px;
    selection-background-color: {p['selection']}; selection-color: {p['selection_text']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{ padding: 5px 8px; min-height: 18px; }}
QPlainTextEdit, QTextEdit {{ padding: 4px; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border-color: {p['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {p['faint']}; background: {p['bg2']}; }}
QLineEdit[kind="title"] {{ background: transparent; border: none; border-radius: 0; padding: 0;
                          font-family: "Literata"; font-size: 22pt; color: {p['text']}; min-height: 44px; }}
QLineEdit[kind="title-small"] {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
                                padding: 2px 4px; font-size: 12pt; font-weight: 600; }}
QLineEdit[kind="title-small"]:hover {{ border-color: {p['border']}; }}
QLineEdit[kind="title-small"]:focus {{ border-color: {p['accent']}; background: {p['bg3']}; }}
QLineEdit[kind="search"] {{ border-radius: 15px; padding: 5px 10px; background: {p['bg3']}; }}
QLineEdit[kind="flat"], QPlainTextEdit[kind="flat"] {{ background: transparent; border: 1px solid transparent; }}
QLineEdit[kind="flat"]:hover, QPlainTextEdit[kind="flat"]:hover {{ border-color: {p['border_soft']}; }}
QLineEdit[kind="flat"]:focus, QPlainTextEdit[kind="flat"]:focus {{ border-color: {p['accent']};
                                                                   background: {p['bg3']}; }}
QPlainTextEdit[kind="field"] {{ background: {p['bg3']}; }}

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
QTreeView::item, QListView::item {{ padding: 4px 2px; border: none; }}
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
QTabBar::tab {{ background: transparent; color: {p['muted']}; padding: 7px 14px; border: none;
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
QFrame[line="h"] {{ background: {p['border_soft']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame[line="v"] {{ background: {p['border']}; max-width: 1px; min-width: 1px; border: none; }}
QWidget#BottomBar {{ background: {p['bg0']}; border-top: 1px solid {p['border_soft']}; }}
QWidget#BottomBar QLabel {{ color: {p['muted']}; font-size: 8.5pt; }}
QWidget#BottomBar QToolButton {{ font-size: 8.5pt; color: {p['muted']}; padding: 1px 6px; }}
QWidget#FormatBar {{ background: {p['bg2']}; border-bottom: 1px solid {p['border_soft']}; }}
QWidget#FindBar {{ background: {p['bg1']}; border-top: 1px solid {p['border']}; }}
QWidget#Header {{ background: {p['bg2']}; border-bottom: 1px solid {p['border_soft']}; }}
QWidget#PanelHeader {{ background: transparent; }}
QWidget#FocusOverlay {{ background: transparent; }}
QWidget#FocusOverlay QLabel {{ color: {p['editor_muted']}; }}

QTextEdit#Editor {{ background: {p['editor_bg']}; color: {p['editor_text']}; border: none; border-radius: 0;
    padding: 0; selection-background-color: {p['selection']}; selection-color: {p['selection_text']}; }}
QTextEdit[kind="notes"] {{ background: {p['bg2']}; color: {p['editor_text']}; border: 1px solid {p['border_soft']};
    border-radius: 8px; padding: 6px; }}
QTextEdit[kind="notes"]:focus {{ border-color: {p['accent']}; }}

QMessageBox QLabel {{ min-width: 260px; }}
QDialog QLabel[role="hint"] {{ color: {p['muted']}; font-size: 8.5pt; }}
QLabel[role="hint"] {{ color: {p['muted']}; font-size: 8.5pt; }}
"""
