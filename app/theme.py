"""Light/dark themes, line icons, and the transparent icon button."""
from string import Template

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QPushButton

THEMES = {
    "dark": dict(bg="#111318", side="#16181e", border="#23262f", hover="#1f222b", btn="#222632", text="#e6e8ee",
                 muted="#8a90a0", accent="#4f7cff", accent_soft="#1e2a4d"),
    "light": dict(bg="#f2f3f6", side="#ffffff", border="#e4e6eb", hover="#eef0f4", btn="#ffffff", text="#1d2027",
                  muted="#7a8090", accent="#2f6bff", accent_soft="#e6eeff"),
}
T = dict(THEMES["dark"])  # current theme, read at paint time

STYLE = Template("""
* { font-family: 'Segoe UI'; font-size: 13px; color: $text; }
QMainWindow, QDialog, QWidget#root, QMessageBox { background: $bg; }
QFrame#sidebar { background: $side; border-right: 1px solid $border; }
QToolButton#nav { background: transparent; border: none; border-radius: 12px; padding: 8px 2px 6px 2px;
                  font-size: 11px; color: $muted; }
QToolButton#nav:hover { background: $hover; }
QToolButton#nav:checked { background: $accent_soft; color: $accent; }
QToolTip { background: $side; color: $text; border: 1px solid $border; padding: 4px 8px; }
QLabel { background: transparent; }
QLabel#title { font-size: 20px; font-weight: 600; }
QLabel#muted { color: $muted; }
QLabel#section { color: $muted; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#moves { font-size: 15px; font-weight: 600; }
QLabel#video { background: #0b0c10; border-radius: 12px; }
QPlainTextEdit#log { background: $side; border: 1px solid $border; border-radius: 14px; padding: 12px;
                     font-family: Consolas; font-size: 13px; selection-background-color: $accent; }
QTreeWidget { background: $side; border: 1px solid $border; border-radius: 14px; padding: 8px; outline: none;
              show-decoration-selected: 0; }
QTreeWidget::item { padding: 6px; border-radius: 8px; }
QTreeWidget::branch { background: $side; }
QTreeWidget::item:hover { background: $hover; }
QTreeWidget::item:selected { background: $accent_soft; color: $text; }
QFrame#card { background: $side; border: 1px solid $border; border-radius: 14px; }
QSpinBox, QComboBox { background: $btn; border: 1px solid $border; border-radius: 10px; padding: 8px 12px; }
QSpinBox::up-button, QSpinBox::down-button { width: 0; border: none; }
QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: $side; selection-background-color: $accent_soft; }
QPushButton { background: $btn; border: 1px solid $border; border-radius: 10px; padding: 10px 14px; }
QPushButton:hover { background: $hover; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: $accent; border: none; color: white; font-weight: 600; }
QPushButton#primary:disabled { background: $accent_soft; color: $muted; }
""")


def text_on(color):
    """Black or white, whichever is readable on this color."""
    c = QColor(color)
    return "#15171c" if c.red() * 11 + c.green() * 16 + c.blue() * 5 > 140 * 32 else "#ffffff"


def use(name):
    T.clear()
    T.update(THEMES[name])
    return STYLE.substitute(T)


_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round">{d}</svg>')
ICONS = {
    "cube": '<path d="M12 2.5 3.5 7v10l8.5 4.5 8.5-4.5V7z"/><path d="M3.5 7 12 11.5 20.5 7M12 11.5v10"/>',
    "machine": '<path d="M4 7h16M4 20.5h16M6 7v13.5M18 7v13.5M9 7V3h6v4M12 7v3.5M12 16.5v4"/>'
               '<rect x="9" y="10.5" width="6" height="6" rx="1"/>',
    "camera": '<path d="M3 8.5a2 2 0 0 1 2-2h2.2l1.6-2.2h6.4l1.6 2.2H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1'
              '-2-2z"/><circle cx="12" cy="13" r="3.8"/>',
    "sliders": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.7"/><circle cx="8" cy="17" r="2.7"/>',
    "log": '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M2.5 12h2'
           'M19.5 12h2M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "moon": '<path d="M20.5 13.2A8.5 8.5 0 1 1 10.8 3.5a6.6 6.6 0 0 0 9.7 9.7z"/>',
    "shuffle": '<path d="M3 7h3.5c2 0 3 1 4.2 2.8l2.6 4.4c1.2 1.8 2.2 2.8 4.2 2.8H21M18 14l3 3-3 3M3 17h3.5c1.3 0 '
               '2.2-.4 3-1.2M14.5 8.2c.8-.8 1.7-1.2 3-1.2H21M18 4l3 3-3 3"/>',
    "play": '<path d="M7.5 4.8v14.4L19 12z"/>',
    "ccw": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 3.5v5h5"/>',
    "cw": '<path d="M20.5 12a8.5 8.5 0 1 1-2.6-6.1l2.6 2.6"/><path d="M20.5 3.5v5h-5"/>',
    "half": '<path d="M3.8 11a8.3 8.3 0 0 1 14.6-4.4L20.5 9M20.5 4v5h-5M20.2 13a8.3 8.3 0 0 1-14.6 4.4L3.5 15M3.5 20v-5h5"/>',
    "power": '<path d="M12 3v9M6.8 6.6a8 8 0 1 0 10.4 0"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 3.5v5h5M12 7.5V12l3.2 2"/>',
    "up": '<path stroke-width="2.6" d="M3 17l9-9 9 9"/>',
    "down": '<path stroke-width="2.6" d="M3 7l9 9 9-9"/>',
    "left": '<path stroke-width="2.6" d="M17 3l-9 9 9 9"/>',
    "right": '<path stroke-width="2.6" d="M7 3l9 9-9 9"/>',
}


def _svg(name, color):
    return QSvgRenderer(QByteArray(_SVG.format(c=color, d=ICONS[name]).encode()))


def _pixmap(name, color, size=48):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    _svg(name, color).render(p)
    p.end()
    return pm


def nav_icon(name):
    """Muted when idle, accent when checked."""
    icon = QIcon(_pixmap(name, T["muted"]))
    icon.addPixmap(_pixmap(name, T["accent"]), QIcon.Normal, QIcon.On)
    return icon


class IconButton(QPushButton):
    """Transparent round icon button; a faint circle shows only on hover/press."""

    def __init__(self, icon, tip, primary=False, size=56, **kw):
        super().__init__(**kw)
        self.icon_name, self.primary, self.pad = icon, primary, round(size * 0.27)
        self.setToolTip(tip)
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.3)
        if self.isDown() or self.underMouse():
            c = QColor(T["text"])
            c.setAlphaF(0.14 if self.isDown() else 0.07)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QRectF(self.rect()).adjusted(2, 2, -2, -2))
        _svg(self.icon_name, T["accent"] if self.primary else T["text"]).render(
            p, QRectF(self.rect()).adjusted(self.pad, self.pad, -self.pad, -self.pad))
