"""Clean Buster desktop window (PySide6 / Qt). Scanning and deleting live in engine.py and apps.py."""
import ctypes
import os
import re
import subprocess
import sys
import time

from PySide6.QtCore import QAbstractTableModel, QByteArray, QModelIndex, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QProgressBar,
    QPushButton, QRadioButton, QScrollArea, QSizePolicy, QStackedWidget, QStyledItemDelegate, QTableView, QTableWidget,
    QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from cleanbuster import __version__, apps, engine, finder, settings

DAY = 86400

# ---------------------------------------------------------------- formatting

def fmt(b):
    if b is None:
        return "—"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    b = float(b)
    while b >= 1024 and i < len(units) - 1:
        b /= 1024
        i += 1
    return f"{int(b)} {units[i]}" if i == 0 else f"{b:.0f} {units[i]}" if b >= 100 else f"{b:.1f} {units[i]}"


def ago(t):
    if not t:
        return "No record"
    d = (time.time() - t) / DAY
    if d < 1:
        return "Today"
    if d < 2:
        return "Yesterday"
    if d < 31:
        return f"{int(d)} days ago"
    if d < 365:
        m = max(1, int(d / 30.4))
        return "1 month ago" if m == 1 else f"{m} months ago"
    y = d / 365
    return "1 year ago" if y < 2 else f"{int(y)} years ago"


def date(t):
    return time.strftime("%d %b %Y", time.localtime(t)) if t else "—"


# ---------------------------------------------------------------- theme

LIGHT = dict(bg="#f4f5f7", panel="#ffffff", side="#fbfbfc", line="#e3e6eb", line2="#eff1f4", text="#16181d",
             muted="#667085", faint="#98a2b3", accent="#0f766e", accent2="#14b8a6", accentSoft="#e3f4f1",
             onAccent="#ffffff", danger="#c2410c", dangerSoft="#fff1ea", warn="#b45309", warnSoft="#fff6e0",
             sel="#d9f0ec", box="#b6bec9")
DARK = dict(bg="#111317", panel="#181b21", side="#14171c", line="#2a2f38", line2="#20242b", text="#e7e9ee",
            muted="#9aa3b2", faint="#6b7280", accent="#2dd4bf", accent2="#14b8a6", accentSoft="#123331",
            onAccent="#062b28", danger="#e8590c", dangerSoft="#36210f", warn="#fbbf24", warnSoft="#2e250f",
            sel="#16403c", box="#4b5563")
C = dict(LIGHT)

TYPE_COLORS = {"Video": "#2563eb", "Images": "#0ea5e9", "Audio": "#8b5cf6", "Archives": "#f59e0b",
               "Installers": "#ef4444", "Disk images": "#ec4899", "Documents": "#10b981",
               "3D & projects": "#14b8a6", "Other": "#94a3b8"}

ICONS = {
    "overview": '<path d="M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 4v3h6V4z"/>',
    "junk": '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v5M14 11v5"/>',
    "large": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 14l3-3 3 3M12 11v6"/>',
    "old": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "apps": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "suggest": '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    "memory": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
    "shield": '<path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"/>',
    "warn": '<path d="M12 9v4M12 17h.01M10.3 3.9L2 18a2 2 0 0 0 1.7 3h16.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "drive": '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2.5-8h9L19 13M7 16.5h.01"/>',
    "check": '<path d="M5 12l5 5L20 7"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5h.01"/>',
    "ok": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.5 2.5L16 9.5"/>',
    "logo": '<path d="M4 7h16M7 7l1 12h8l1-12M10 7V4h4v3"/>',
}


def svg_pixmap(name, color, size=20, stroke=1.8):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name, color, size=20):
    return QIcon(svg_pixmap(name, color, size))


def app_icon():
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#0f766e"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.24, s * 0.24)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#ffffff" '
               f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{ICONS["logo"]}</svg>')
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(s * .16, s * .16, s * .68, s * .68))
        p.end()
        ic.addPixmap(pm)
    return ic


def _ui_assets():
    """Small SVGs that the stylesheet references for check marks."""
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "cleanbuster-ui")
    os.makedirs(d, exist_ok=True)
    col = C["onAccent"]
    files = {
        "check.svg": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        "partial.svg": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M4 8h8" stroke="{col}" stroke-width="2" stroke-linecap="round"/></svg>',
    }
    for name, body in files.items():
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            f.write(body)
    return d.replace("\\", "/")


def stylesheet():
    c = C
    ui_dir = _ui_assets()
    return f"""
    QWidget {{ color: {c['text']}; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 10pt; }}
    QMainWindow, #Main {{ background: {c['bg']}; }}
    #Sidebar {{ background: {c['side']}; border-right: 1px solid {c['line']}; }}
    #Brand {{ font-size: 12pt; font-weight: 600; }}
    #Muted, .muted {{ color: {c['muted']}; }}
    #H1 {{ font-size: 18pt; font-weight: 600; }}
    #H2 {{ font-size: 11pt; font-weight: 600; }}
    #Sub {{ color: {c['muted']}; }}
    #Freed {{ font-size: 17pt; font-weight: 600; }}
    QPushButton#Nav {{ text-align: left; border: 0; border-radius: 8px; padding: 0; background: transparent; }}
    QPushButton#Nav:hover {{ background: {c['line2']}; }}
    QPushButton#Nav:checked {{ background: {c['accentSoft']}; }}
    QPushButton {{ border: 1px solid {c['line']}; background: {c['panel']}; border-radius: 7px; padding: 7px 16px; font-weight: 600; }}
    QPushButton:hover {{ background: {c['line2']}; }}
    QPushButton:disabled {{ color: {c['faint']}; }}
    QPushButton[kind="primary"] {{ background: {c['accent']}; color: {c['onAccent']}; border-color: {c['accent']}; }}
    QPushButton[kind="primary"]:hover {{ background: {c['accent2']}; }}
    QPushButton[kind="primary"]:disabled {{ background: {c['line']}; border-color: {c['line']}; color: {c['faint']}; }}
    QPushButton[kind="danger"] {{ background: {c['danger']}; color: #ffffff; border-color: {c['danger']}; }}
    QPushButton[kind="danger"]:disabled {{ background: {c['line']}; border-color: {c['line']}; color: {c['faint']}; }}
    QPushButton[kind="link"] {{ border: 0; background: transparent; color: {c['accent']}; padding: 2px 4px; }}
    QPushButton[kind="link"]:hover {{ text-decoration: underline; }}
    QPushButton[kind="tab"]:checked {{ background: {c['accentSoft']}; color: {c['accent']}; border-color: {c['accent2']}; }}
    QComboBox, QLineEdit {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 7px; padding: 5px 9px; min-height: 20px; }}
    QComboBox:focus, QLineEdit:focus {{ border-color: {c['accent2']}; }}
    QComboBox QAbstractItemView {{ background: {c['panel']}; border: 1px solid {c['line']}; selection-background-color: {c['accentSoft']}; selection-color: {c['text']}; }}
    #Card, #DriveCard {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 12px; }}
    #Card:hover {{ border-color: {c['accent2']}; }}
    #Banner {{ background: {c['warnSoft']}; border: 1px solid {c['line']}; border-radius: 12px; }}
    #Note {{ background: {c['panel']}; border: 1px dashed {c['line']}; border-radius: 12px; }}
    #ActionBar {{ background: {c['panel']}; border-top: 1px solid {c['line']}; }}
    #Toast {{ background: {c['panel']}; border: 1px solid {c['line']}; border-left: 4px solid {c['accent2']}; border-radius: 10px; }}
    #Toast[err="true"] {{ border-left-color: {c['danger']}; }}
    #WarnBox {{ background: {c['warnSoft']}; color: {c['warn']}; border-radius: 8px; padding: 8px 10px; }}
    #FixBox {{ background: {c['accentSoft']}; border-radius: 8px; padding: 9px 11px; }}
    #LiveWarn {{ background: {c['dangerSoft']}; color: {c['danger']}; border-radius: 8px; padding: 9px 11px; }}
    #Tag {{ background: {c['warnSoft']}; color: {c['warn']}; border-radius: 8px; padding: 1px 7px; font-size: 8.5pt; font-weight: 600; }}
    QTableView, QTreeWidget, QTableWidget, QListWidget {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 10px;
        gridline-color: transparent; selection-background-color: {c['sel']}; selection-color: {c['text']}; alternate-background-color: {c['panel']}; outline: 0; }}
    QTableView::item, QTreeWidget::item, QTableWidget::item {{ padding: 4px 6px; border-bottom: 1px solid {c['line2']}; }}
    QHeaderView::section {{ background: {c['side']}; color: {c['muted']}; border: 0; border-bottom: 1px solid {c['line']};
        padding: 7px 8px; font-weight: 600; font-size: 9pt; }}
    QProgressBar {{ background: {c['line2']}; border: 0; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {c['accent2']}; border-radius: 4px; }}
    QProgressBar[hot="true"]::chunk {{ background: {c['danger']}; }}
    QScrollArea {{ border: 0; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {c['line']}; border-radius: 4px; min-width: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QRadioButton#Mode {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 9px; padding: 9px 10px; }}
    QRadioButton#Mode:checked {{ border-color: {c['accent2']}; background: {c['accentSoft']}; }}
    QDialog {{ background: {c['panel']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 4px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {c['accentSoft']}; }}
    QCheckBox::indicator, QTreeView::indicator, QTableView::indicator {{ width: 15px; height: 15px; border: 1px solid {c['box']};
        border-radius: 4px; background: {c['panel']}; }}
    QCheckBox::indicator:checked, QTreeView::indicator:checked, QTableView::indicator:checked {{
        background: {c['accent']}; border-color: {c['accent']}; image: url({ui_dir}/check.svg); }}
    QTreeView::indicator:indeterminate {{ background: {c['accent']}; border-color: {c['accent']}; image: url({ui_dir}/partial.svg); }}
    QCheckBox::indicator:disabled, QTreeView::indicator:disabled {{ background: {c['line2']}; border-color: {c['line']}; }}
    QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {c['box']}; background: {c['panel']}; }}
    QRadioButton::indicator:checked {{ border: 5px solid {c['accent']}; width: 6px; height: 6px; }}
    QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 4px; }}
    """


def apply_theme(app):
    dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    C.clear()
    C.update(DARK if dark else LIGHT)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in [(QPalette.Window, "bg"), (QPalette.Base, "panel"), (QPalette.AlternateBase, "panel"),
                      (QPalette.Text, "text"), (QPalette.WindowText, "text"), (QPalette.Button, "panel"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"), (QPalette.HighlightedText, "onAccent"),
                      (QPalette.ToolTipBase, "panel"), (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "faint"),
                      (QPalette.Mid, "line"), (QPalette.Light, "panel"), (QPalette.Dark, "line")]:
        pal.setColor(role, QColor(C[key]))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(C["faint"]))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(C["faint"]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())


# ---------------------------------------------------------------- small widgets

def label(text="", name=None, wrap=False):
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def button(text, kind=None, slot=None):
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def hbox(*items, spacing=8, margins=(0, 0, 0, 0)):
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for it in items:
        if it == "stretch":
            lay.addStretch(1)
        elif isinstance(it, QWidget):
            lay.addWidget(it)
        else:
            lay.addLayout(it)
    return lay


class JobRunner(QObject):
    """Runs an engine job in its worker thread and reports back on the UI thread."""
    progress = Signal(dict)
    finished = Signal(object)

    def __init__(self, parent, kind, fn, *args):
        super().__init__(parent)
        self.job = engine.start_job(kind, fn, *args)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(150)

    def _tick(self):
        self.progress.emit(dict(self.job.progress or {}))
        if self.job.status != "running":
            self.timer.stop()
            self.finished.emit(self.job)

    def cancel(self):
        self.job.cancelled = True


class ProgressRow(QWidget):
    def __init__(self, cancellable=False):
        super().__init__()
        self.bar = QProgressBar()
        self.bar.setFixedWidth(260)
        self.text = label("", "Muted")
        self.text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.stop = button("Stop", "link")
        self.stop.setVisible(cancellable)
        lay = hbox(self.bar, self.text, self.stop, spacing=12)
        lay.setStretch(1, 1)
        self.setLayout(lay)
        self.hide()

    def start(self, busy=True):
        self.bar.setRange(0, 0 if busy else 100)
        self.text.setText("Starting…")
        self.show()

    def set(self, text, value=None, total=None):
        self.text.setText(text)
        if value is not None and total:
            self.bar.setRange(0, total)
            self.bar.setValue(value)


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.title = label("", "H2")
        self.body = label("", "Muted", wrap=True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        self.setFixedWidth(360)
        self.timer = QTimer(self, singleShot=True, timeout=self.hide)
        self.hide()

    def place(self):
        par = self.parent()
        self.move(par.width() - self.width() - 24, par.height() - self.height() - 78)

    def show_msg(self, title, body="", err=False):
        self.setProperty("err", "true" if err else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.title.setText(title)
        self.body.setText(body)
        self.body.setVisible(bool(body))
        self.adjustSize()
        self.place()
        self.raise_()
        self.show()
        self.timer.start(6500)


class TypeBar(QWidget):
    """Stacked bar of space used per file type."""

    def __init__(self):
        super().__init__()
        self.types = []
        self.setFixedHeight(12)

    def set_types(self, types):
        self.types = [t for t in types if t["size"] > 0]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["line2"]))
        p.drawRoundedRect(r, 6, 6)
        total = sum(t["size"] for t in self.types) or 1
        x = 0.0
        p.setClipRect(r)
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.setClipPath(path)
        for t in self.types:
            w = r.width() * t["size"] / total
            p.setBrush(QColor(TYPE_COLORS.get(t["type"], "#94a3b8")))
            p.drawRect(QRectF(x, 0, w + 0.5, r.height()))
            x += w
        p.end()


# ---------------------------------------------------------------- confirm dialog

class ConfirmDialog(QDialog):
    def __init__(self, parent, title, text, items, warn="", mode=False, ok_text="Delete", ack=""):
        super().__init__(parent)
        self.setWindowTitle("Confirm")
        self.setMinimumWidth(580)
        self.result_mode = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(svg_pixmap("warn", C["danger"], 30))
        lay.addWidget(ic)
        lay.addWidget(label(title, "H1"))
        lay.addWidget(label(text, "Sub", wrap=True))
        if warn:
            w = label(warn, "WarnBox", wrap=True)
            lay.addWidget(w)
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.NoSelection)
        lst.setTextElideMode(Qt.ElideMiddle)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lst.setWordWrap(False)
        for a, b in items[:500]:
            lst.addItem(f"{b:>10}    {a}")
        if len(items) > 500:
            lst.addItem(f"…and {len(items) - 500} more")
        f = QFont(["Cascadia Mono", "Consolas"])
        f.setPointSizeF(9)
        lst.setFont(f)
        lst.setMaximumHeight(min(240, 34 + 24 * min(len(items), 9)))
        lay.addWidget(lst)
        self.recycle = self.permanent = None
        if mode:
            self.recycle = QRadioButton("Move to Recycle Bin  —  recommended, you can restore them later")
            self.permanent = QRadioButton("Delete permanently  —  frees space now, cannot be undone")
            for r in (self.recycle, self.permanent):
                r.setObjectName("Mode")
                lay.addWidget(r)
            self.recycle.setChecked(True)
        lay.addSpacing(6)
        cancel = button("Cancel", None, self.reject)
        ok = button(ok_text, "danger", self.accept)
        cancel.setDefault(True)
        if ack:
            chk = QCheckBox(ack)
            chk.setStyleSheet(f"color: {C['danger']}; font-weight: 600;")
            ok.setEnabled(False)
            chk.toggled.connect(ok.setEnabled)
            lay.addWidget(chk)
        lay.addLayout(hbox("stretch", cancel, ok))

    def ask(self):
        if self.exec() != QDialog.Accepted:
            return None
        if self.recycle is None:
            return True
        return "recycle" if self.recycle.isChecked() else "delete"


# ---------------------------------------------------------------- impact / info

LEVELS = {"safe": ("Safe to delete", "accent", "ok"), "caution": ("Check first", "warn", "info"),
          "risky": ("Risky: may break something", "danger", "warn")}
SHORT = {"safe": "Safe", "caution": "Check first", "risky": "Risky"}
LEVEL_RANK = {"safe": 0, "caution": 1, "risky": 2}


def level_pixmap(level, size=16):
    _, col, ic = LEVELS[level]
    return svg_pixmap(ic, C[col], size)


def level_color(level):
    return QColor(C[LEVELS[level][1]])


def plain(text, name=None):
    lb = label(text, name, wrap=True)
    lb.setTextFormat(Qt.PlainText)
    return lb


class InfoDialog(QDialog):
    """Explains what deleting an item would do."""

    def __init__(self, parent, heading, impact, facts=(), path=None, live=None, reveal=None, action="delete it"):
        super().__init__(parent)
        self.setWindowTitle(f"What happens if you {action}?")
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        level = impact["level"]
        text, col, _ = LEVELS[level]
        ic = QLabel()
        ic.setPixmap(level_pixmap(level, 22))
        verdict = label(text if action in ("delete it", "clean it") or level != "safe" else "Safe")
        verdict.setStyleSheet(f"color: {C[col]}; font-weight: 700; font-size: 11pt;")
        lay.addLayout(hbox(ic, verdict, "stretch"))
        h = plain(heading, "H1")
        lay.addWidget(h)
        if impact.get("title"):
            lay.addWidget(plain(impact["title"], "Sub"))
        if path:
            pl = plain(path, "Muted")
            pl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(pl)
        lay.addSpacing(4)
        lay.addWidget(label(f"What happens if you {action}", "H2"))
        for e in impact.get("effects", []):
            row = QHBoxLayout()
            dot = label("•")
            dot.setStyleSheet(f"color: {C[col]}; font-weight: 700;")
            row.addWidget(dot, 0, Qt.AlignTop)
            row.addWidget(plain(e), 1, Qt.AlignTop)
            lay.addLayout(row)
        if impact.get("fix"):
            lay.addWidget(plain("Better way:  " + impact["fix"], "FixBox"))
        if live is not None:
            if not live.get("exists", True):
                lay.addWidget(plain("This file no longer exists.", "WarnBox"))
            elif live.get("in_use"):
                lay.addWidget(plain("Open in a running program right now. Close that program first, otherwise "
                                    "deleting will fail (and the program could misbehave).", "LiveWarn"))
            else:
                lay.addWidget(plain("Not open in any running program right now.", "Muted"))
        if facts:
            grid = QGridLayout()
            grid.setHorizontalSpacing(18)
            grid.setVerticalSpacing(4)
            for i, (k, v) in enumerate(facts):
                grid.addWidget(label(k, "Muted"), i, 0, Qt.AlignTop)
                grid.addWidget(plain(str(v)), i, 1)
            grid.setColumnStretch(1, 1)
            lay.addSpacing(4)
            lay.addLayout(grid)
        lay.addSpacing(8)
        btns = ["stretch"]
        if reveal:
            btns.append(button("Show in File Explorer", None, reveal))
        close = button("Close", "primary", self.accept)
        close.setDefault(True)
        btns.append(close)
        lay.addLayout(hbox(*btns))


def app_impact(a):
    """What uninstalling an app does."""
    name = a["name"]
    if a["runtime"]:
        return dict(level="risky", title="Shared component",
                    effects=["Other programs use this (a runtime, driver, SDK or framework).",
                             "Removing it can make those programs fail to start or show “missing DLL” errors."],
                    fix="Leave it installed unless you know nothing needs it.")
    if re.search(r"add-?in|plug-?in|extension|integration|helper|service|launcher", name, re.I):
        return dict(level="caution", title="Add-on for another program",
                    effects=[f"{name} extends another app (for example Office, a browser or a game).",
                             "That app keeps working but loses the features this adds."])
    effects = [f"Removes {name} and its program files.",
               "Documents and projects you made with it are kept; its own settings may be removed.",
               "You can reinstall it later from its website or store."]
    recent = a["last_used"] and a["last_used"] > time.time() - 90 * DAY
    if recent:
        return dict(level="caution", title=f"You used it {ago(a['last_used']).lower()}",
                    effects=["You have used this program recently."] + effects)
    return dict(level="safe", title="Not used recently" if a["last_used"] else "No sign of recent use",
                effects=effects)


# ---------------------------------------------------------------- pages

class Page(QWidget):
    def __init__(self, win, title, subtitle):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(32, 26, 32, 18)
        self.lay.setSpacing(14)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(label(title, "H1"))
        head.addWidget(label(subtitle, "Sub", wrap=True))
        self.head_actions = QHBoxLayout()
        self.head_actions.setSpacing(8)
        top = QHBoxLayout()
        top.addLayout(head, 1)
        top.addLayout(self.head_actions)
        self.lay.addLayout(top)
        outer.addWidget(body, 1)
        self.action_bar = None
        self.outer = outer

    def add_action_bar(self, ok_text):
        bar = QFrame()
        bar.setObjectName("ActionBar")
        self.sel_label = label("Nothing selected", "Muted")
        self.sel_clear = button("Clear selection", "link")
        self.sel_btn = button(ok_text, "danger")
        self.sel_btn.setEnabled(False)
        bar.setLayout(hbox(self.sel_label, self.sel_clear, "stretch", self.sel_btn, margins=(32, 12, 32, 12)))
        self.outer.addWidget(bar)
        self.action_bar = bar


class OverviewPage(Page):
    def __init__(self, win):
        super().__init__(win, "Overview",
                         "See where your space goes and reclaim it safely. Nothing is deleted until you confirm.")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)

        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bi = QLabel()
        bi.setPixmap(svg_pixmap("shield", C["warn"], 22))
        bt = label("<b>Running without administrator rights.</b> Windows Update cache, system temp files and "
                   "crash dumps can only be cleaned as administrator.", wrap=True)
        self.banner.setLayout(hbox(bi, bt, button("Restart as administrator", None, win.elevate),
                                   spacing=12, margins=(14, 10, 14, 10)))
        hbox_stretch = self.banner.layout()
        hbox_stretch.setStretch(1, 1)
        v.addWidget(self.banner)

        self.drives = QGridLayout()
        self.drives.setSpacing(12)
        v.addLayout(self.drives)

        v.addSpacing(8)
        v.addWidget(label("Clean up", "H2"))
        cards = QGridLayout()
        cards.setSpacing(12)
        self.card_status = {}
        specs = [("junk", "Junk files", "Temp files, caches, crash dumps and logs that are safe to remove."),
                 ("large", "Large files", "The biggest files on your drives, sorted by size."),
                 ("old", "Unused files", "Files you have not opened or changed in months."),
                 ("apps", "Unused apps", "Installed programs you have not launched recently."),
                 ("memory", "Memory", "Running programs, leftover background processes and startup apps."),
                 ("suggest", "Suggestions", "Checks everything and lists what is worth doing first.")]
        for i, (key, title, desc) in enumerate(specs):
            card = QPushButton()
            card.setObjectName("Card")
            card.setCursor(Qt.PointingHandCursor)
            card.setMinimumHeight(150)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
            ic = QLabel()
            ic.setPixmap(svg_pixmap(key, C["accent"], 26))
            st = label("Not scanned")
            st.setStyleSheet(f"color: {C['accent']}; font-weight: 600;")
            d = label(desc, "Sub", wrap=True)
            for w in (ic, label(title, "H2"), d, st):
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
                cl.addWidget(w)
            cl.addStretch(1)
            card.clicked.connect(lambda _=False, k=key: win.go(k, autoscan=True))
            self.card_status[key] = st
            cards.addWidget(card, i // 3, i % 3)
        v.addLayout(cards)

        note = QFrame()
        note.setObjectName("Note")
        nt = label("<b>Also worth a look:</b> Windows keeps a previous Windows installation (Windows.old) and "
                   "system restore points that only Windows itself can remove.", wrap=True)
        nt.setObjectName("Sub")
        note.setLayout(hbox(nt, button("Open Storage Sense", "link", lambda: os.startfile("ms-settings:storagesense")),
                            margins=(14, 10, 14, 10)))
        note.layout().setStretch(0, 1)
        v.addWidget(note)
        v.addStretch(1)
        scroll.setWidget(inner)
        self.lay.addWidget(scroll, 1)
        self.refresh()

    def refresh(self):
        self.banner.setVisible(not engine.is_admin())
        while self.drives.count():
            w = self.drives.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, d in enumerate(engine.fixed_drives()):
            card = QFrame()
            card.setObjectName("DriveCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(8)
            ic = QLabel()
            ic.setPixmap(svg_pixmap("drive", C["muted"], 20))
            kind = "System" if d["system"] else "Cloud / virtual" if d["virtual"] else "Removable" if d["removable"] else ""
            cl.addLayout(hbox(ic, label(f"<b>{d['label']} ({d['root'][:2]})</b>"), "stretch", label(kind, "Muted")))
            bar = QProgressBar()
            pct = int(d["used"] / d["total"] * 1000) if d["total"] else 0
            bar.setRange(0, 1000)
            bar.setValue(pct)
            bar.setProperty("hot", "true" if pct > 900 else "false")
            cl.addWidget(bar)
            cl.addLayout(hbox(label(f"<b>{fmt(d['free'])}</b> free"), "stretch",
                              label(f"{fmt(d['used'])} of {fmt(d['total'])}", "Muted")))
            self.drives.addWidget(card, i // 3, i % 3)


class PathDelegate(QStyledItemDelegate):
    """Shortens long folder paths in the middle, so the folder's own name stays readable."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.textElideMode = Qt.ElideMiddle


class JunkPage(Page):
    def __init__(self, win):
        super().__init__(win, "Junk files",
                         "Caches and temporary files that Windows and your apps rebuild on their own. "
                         "Anything marked “Check first” starts unticked. Passwords and browsing history are never touched.")
        self.scan_btn = button("Scan", "primary", self.scan)
        add = button("Add folder…", None, self.add_folder)
        add.setToolTip("Check a temp or cache folder that Clean Buster does not know")
        self.head_actions.addWidget(add)
        self.head_actions.addWidget(self.scan_btn)
        self.progress = ProgressRow(cancellable=True)
        self.progress.stop.clicked.connect(lambda: self.runner and self.runner.cancel())
        self.lay.addWidget(self.progress)
        self.tree = QTreeWidget()
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.setHeaderLabels(["Category", "Impact", "What gets removed", "Items", "Size"])
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(18)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Interactive)
        h.setSectionResizeMode(1, QHeaderView.Fixed)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tree.setColumnWidth(0, 330)
        self.tree.setItemDelegateForColumn(0, PathDelegate(self.tree))
        self.tree.setColumnWidth(1, 118)
        self.tree.headerItem().setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
        self.tree.headerItem().setTextAlignment(4, Qt.AlignRight | Qt.AlignVCenter)
        self.tree.headerItem().setToolTip(1, "Click a row's impact to see what cleaning it does")
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemChanged.connect(lambda *_: self.update_selection())
        self.empty = label("Click Scan to find junk files. It takes about a minute, because it also looks for temp folders on your drives.", "Sub")
        self.empty.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.empty, 1)
        self.lay.addWidget(self.tree, 1)
        self.tree.hide()
        self.add_action_bar("Clean selected…")
        self.sel_btn.clicked.connect(self.clean)
        self.sel_clear.clicked.connect(lambda: self.set_all(False))
        self.data = None
        self.runner = None

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a temp or cache folder")
        if not path:
            return
        path = os.path.normpath(path)
        why = finder.check_custom(path)
        if why:
            return self.win.toast("Folder not added", why, True)
        folders = settings.custom_folders()
        if engine.norm(path) not in [engine.norm(f) for f in folders]:
            settings.set_custom_folders(folders + [path])
        self.win.toast("Folder added", "It is listed under “Your folders” and starts unticked.")
        self.scan()

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        c = item and self._cat(item.data(0, Qt.UserRole))
        if not c or not c.get("locations"):
            return
        m = QMenu(self)
        m.addAction(QAction("What happens if I clean this?", m, triggered=lambda: self._clicked(item, 1)))
        m.addAction(QAction("Open folder", m, triggered=lambda: os.path.isdir(c["locations"][0]) and os.startfile(c["locations"][0])))
        if c["meta"].get("kind") == "custom":
            m.addAction(QAction("Remove from my folders", m, triggered=lambda: self.forget_folder(c["meta"]["path"])))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def forget_folder(self, path):
        settings.set_custom_folders([f for f in settings.custom_folders() if engine.norm(f) != engine.norm(path)])
        self.scan()

    def _cat(self, cid):
        return next((x for x in self.data["categories"] if x["id"] == cid), None) if self.data and cid else None

    def scan(self):
        if self.win.busy():
            return self.win.toast("Another scan is running", "Wait until it is finished, then try again.", True)
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=False)
        self.runner = JobRunner(self, "junk_scan", engine.scan_junk)
        self.runner.progress.connect(lambda p: p and self.progress.set(f"Checking {p.get('label', '')}…", p.get("step"), p.get("total")))
        self.runner.finished.connect(self._scanned)

    def _scanned(self, job):
        self.runner = None
        self.scan_btn.setEnabled(True)
        self.progress.hide()
        if job.status == "error":
            return self.win.toast("Scan failed", job.error, True)
        if job.status == "cancelled":
            self.win.toast("Scan stopped", "Showing what was found so far.")
        self.load(job.result)

    def load(self, data):
        self.data = data
        self.scan_btn.setText("Scan again")
        self.render()

    def select_ids(self, ids):
        """Tick exactly these rows (used by the Suggestions page)."""
        ids = set(ids)
        first = None
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            hit = False
            for j in range(g.childCount()):
                ch = g.child(j)
                if ch.flags() & Qt.ItemIsUserCheckable:
                    on = ch.data(0, Qt.UserRole) in ids
                    ch.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
                    if on:
                        hit, first = True, first or ch
            g.setExpanded(hit)
        self.tree.blockSignals(False)
        if first:
            self.tree.scrollToItem(first, QAbstractItemView.PositionAtCenter)
        self.update_selection()

    def render(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        cats = self.data["categories"]
        groups = []
        for c in cats:
            if c["group"] not in groups:
                groups.append(c["group"])
        bold = QFont()
        bold.setBold(True)
        for g in groups:
            items = sorted([c for c in cats if c["group"] == g], key=lambda c: -c["size"])
            gi = QTreeWidgetItem([g, "", "", "", fmt(sum(c["size"] for c in items))])
            gi.setFlags(gi.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
            for col in range(5):
                gi.setFont(col, bold)
            gi.setTextAlignment(4, Qt.AlignRight | Qt.AlignVCenter)
            self.tree.addTopLevelItem(gi)
            for c in items:
                lvl = c["impact"]["level"]
                ci = QTreeWidgetItem([c["name"], SHORT[lvl], c["desc"], "" if c["locked"] else f"{c['count']:,}",
                                      c["locked"] or fmt(c["size"])])
                ci.setData(0, Qt.UserRole, c["id"])
                ci.setToolTip(0, c["name"])
                ci.setIcon(1, QIcon(level_pixmap(lvl)))
                ci.setForeground(1, level_color(lvl))
                ci.setToolTip(1, "Click to see what cleaning this does")
                ci.setToolTip(2, c["desc"] + ("\n\n" + "\n".join(c.get("locations", [])) if c.get("locations") else ""))
                ci.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
                ci.setTextAlignment(4, Qt.AlignRight | Qt.AlignVCenter)
                usable = not c["locked"] and c["size"] > 0
                ci.setCheckState(0, Qt.Checked if usable and c["default"] else Qt.Unchecked)
                if usable:
                    ci.setFlags(ci.flags() | Qt.ItemIsUserCheckable)
                else:  # stays clickable (for the info icon) but cannot be ticked
                    ci.setFlags(ci.flags() & ~Qt.ItemIsUserCheckable)
                    for col in (0, 2, 3):
                        ci.setForeground(col, QColor(C["faint"]))
                if c["locked"]:
                    ci.setForeground(4, QColor(C["warn"]))
                if not c["default"] and usable and not c["meta"]:
                    ci.setText(0, c["name"] + "  (optional)")
                gi.addChild(ci)
            gi.setExpanded(len(items) <= 25 and any(c["size"] for c in items))
        self.tree.blockSignals(False)
        self.empty.hide()
        self.tree.show()
        total = sum(c["size"] for c in cats if not c["locked"])
        self.win.set_badge("junk", fmt(total))
        self.win.overview.card_status["junk"].setText(f"{fmt(total)} found")
        self.update_selection()

    def selected(self):
        usable = {c["id"] for c in self.data["categories"] if not c["locked"] and c["size"] > 0} if self.data else set()
        out = []
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                ch = g.child(j)
                if ch.checkState(0) == Qt.Checked and ch.data(0, Qt.UserRole) in usable:
                    out.append(ch.data(0, Qt.UserRole))
        return out

    def _clicked(self, item, col):
        cid = item.data(0, Qt.UserRole)
        if col != 1 or not cid:
            return
        c = self._cat(cid)
        admin = c["locked"] == "Needs admin"
        facts = [("Size", "Needs administrator rights to measure" if admin else fmt(c["size"])),
                 ("Items", "—" if admin else f"{c['count']:,}")]
        if c.get("locations"):
            facts.append(("Location", "\n".join(c["locations"][:4])))
        imp = dict(c["impact"], title=c["desc"])
        InfoDialog(self, c["name"], imp, facts, action="clean it").exec()

    def set_all(self, on):
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                ch = g.child(j)
                if ch.flags() & Qt.ItemIsUserCheckable:
                    ch.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def update_selection(self):
        if not self.data:
            return
        ids = set(self.selected())
        sel = [c for c in self.data["categories"] if c["id"] in ids]
        size = sum(c["size"] for c in sel)
        self.sel_label.setText(f"{len(sel)} item{'s' if len(sel) != 1 else ''} selected  ·  {fmt(size)}" if sel else "Nothing selected")
        self.sel_btn.setEnabled(bool(sel))

    def clean(self):
        if self.win.busy():
            return self.win.toast("A scan is running", "Wait until it is finished, then try again.", True)
        ids = set(self.selected())
        sel = [c for c in self.data["categories"] if c["id"] in ids]
        size = sum(c["size"] for c in sel)
        check = [c for c in sel if c["impact"]["level"] != "safe" and c["id"] != "recycle_bin"]
        warn = []
        if "recycle_bin" in ids:
            warn.append("Emptying the Recycle Bin removes everything in it for good.")
        if check:
            warn.append(f"{len(check)} marked “Check first” or “Risky”: " + ", ".join(c["name"] for c in check[:3]) +
                        (" and more" if len(check) > 3 else "") + ". Click Impact in the list to see what each one does.")
        ok = ConfirmDialog(
            self, f"Clean {fmt(size)}?",
            f"{len(sel)} item{'s' if len(sel) != 1 else ''} will be deleted permanently, not moved to the Recycle Bin. "
            "Files in use by a running app are skipped.",
            [(c["name"], fmt(c["size"])) for c in sel], warn="\n".join(warn),
            ok_text="Clean now", ack="I checked these and no longer need them" if check else "").ask()
        if not ok:
            return
        self.sel_btn.setEnabled(False)
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=False)
        self.runner = JobRunner(self, "junk_clean", engine.clean_junk, [c["id"] for c in sel])
        self.runner.progress.connect(lambda p: p and self.progress.set(f"Cleaning {p.get('label', '')}…", p.get("step"), p.get("total")))
        self.runner.finished.connect(self._cleaned)

    def _cleaned(self, job):
        self.runner = None
        self.progress.hide()
        if job.status == "error":
            self.scan_btn.setEnabled(True)
            return self.win.toast("Cleaning failed", job.error, True)
        r = job.result
        skipped = sum(c["failed"] for c in r["categories"])
        self.win.add_freed(r["freed"])
        self.win.toast(f"Freed {fmt(r['freed'])}",
                       f"{skipped:,} files were in use and skipped." if skipped else "All selected junk was removed.")
        self.win.overview.refresh()
        self.scan()


class FileModel(QAbstractTableModel):
    HEAD = ["Name", "Impact", "Folder", "Type", "Last used", "Size"]

    def __init__(self):
        super().__init__()
        self.rows = []
        self.checked = set()
        self.sort_key = ("size", True)

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self._apply_sort()
        self.endResetModel()

    def rowCount(self, _=QModelIndex()):
        return len(self.rows)

    def columnCount(self, _=QModelIndex()):
        return 6

    def headerData(self, s, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEAD[s]
        if o == Qt.Horizontal and role == Qt.ToolTipRole and s == 1:
            return "Click a file's impact to see what deleting it would do"
        if o == Qt.Horizontal and role == Qt.TextAlignmentRole and s == 5:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def data(self, idx, role=Qt.DisplayRole):
        r = self.rows[idx.row()]
        c = idx.column()
        lvl = r["impact"]["level"]
        if role == Qt.DisplayRole:
            kind = f"Copy, set {r['copy']}" if r.get("copy") else r["type"]
            return [r["name"], SHORT[lvl], r["dir"], kind, ago(r["used"]), fmt(r["size"])][c]
        if role == Qt.CheckStateRole and c == 0:
            return Qt.Checked if r["id"] in self.checked else Qt.Unchecked
        if role == Qt.ToolTipRole:
            if c == 0:
                return r["path"]
            if c == 1:
                return r["impact"]["title"] + "\n\nClick for details: what breaks if you delete it."
            if c == 2:
                return r["dir"]
            if c == 4:
                return f"Modified {date(r['mtime'])}\nLast opened {date(r['atime'])}"
        if role == Qt.DecorationRole and c == 1:
            return level_pixmap(lvl)
        if role == Qt.TextAlignmentRole and c == 5:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.ForegroundRole:
            if c == 1:
                return level_color(lvl)
            if c in (2, 3, 4):
                return QColor(C["muted"])
        return None

    def flags(self, idx):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        return f | Qt.ItemIsUserCheckable if idx.column() == 0 else f

    def setData(self, idx, value, role=Qt.EditRole):
        if role == Qt.CheckStateRole and idx.column() == 0:
            rid = self.rows[idx.row()]["id"]
            if Qt.CheckState(value) == Qt.Checked:
                self.checked.add(rid)
            else:
                self.checked.discard(rid)
            self.dataChanged.emit(idx, idx, [Qt.CheckStateRole])
            return True
        return False

    def sort(self, column, order=Qt.AscendingOrder):
        key = ["name", "_impact", "dir", "type", "used", "size"][column]
        self.sort_key = (key, order == Qt.DescendingOrder)
        self.layoutAboutToBeChanged.emit()
        self._apply_sort()
        self.layoutChanged.emit()

    def _apply_sort(self):
        key, rev = self.sort_key
        if key == "_impact":
            self.rows.sort(key=lambda r: (LEVEL_RANK[r["impact"]["level"]], -r["size"]), reverse=rev)
        else:
            self.rows.sort(key=lambda r: (r[key], r.get("copy", 0)) if key == "size" else r[key].lower() if isinstance(r[key], str) else r[key], reverse=rev)

    def set_checked_rows(self, rows, on):
        for r in rows:
            (self.checked.add if on else self.checked.discard)(r["id"])
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, 0), [Qt.CheckStateRole])


class FilesPage(Page):
    """Shared by "Large files" and "Unused files"; both views read the same storage scan."""

    def __init__(self, win, kind):
        self.kind = kind
        if kind == "large":
            super().__init__(win, "Large files", "The biggest files across your drives. Windows, Program Files and "
                                                 "other system folders are left out.")
        else:
            super().__init__(win, "Unused files", "Files you have not opened or changed for a long time. Old "
                                                  "downloads and installers are usually safe to let go.")
        if kind == "large":
            self.scope = QComboBox()
            self.scope.setMinimumWidth(190)
            self.scope.setMaximumWidth(280)
            self.scope.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.scope.activated.connect(self._scope_changed)
            self.head_actions.addWidget(self.scope)
        self.scan_btn = button("Scan", "primary", win.scan_storage)
        self.head_actions.addWidget(self.scan_btn)
        self.progress = ProgressRow(cancellable=True)
        self.progress.stop.clicked.connect(win.cancel_storage)
        self.lay.addWidget(self.progress)

        if kind == "large":
            self.typebar = TypeBar()
            self.legend = label("", "Sub", wrap=True)
            self.lay.addWidget(self.typebar)
            self.lay.addWidget(self.legend)
            self.typebar.hide()
            self.legend.hide()

        tb = QHBoxLayout()
        tb.setSpacing(10)
        if kind == "large":
            self.f_type = QComboBox()
            self.f_type.addItem("All types")
            self.f_min = QComboBox()
            for t, v in [("100 MB", 100), ("250 MB", 250), ("500 MB", 500), ("1 GB", 1024), ("5 GB", 5120)]:
                self.f_min.addItem(t, v * 1024 ** 2)
            self.f_min.setCurrentIndex(2)
            tb.addWidget(label("Type", "Muted"))
            tb.addWidget(self.f_type)
            tb.addWidget(label("At least", "Muted"))
            tb.addWidget(self.f_min)
            self.f_type.currentIndexChanged.connect(self.refilter)
        else:
            self.f_days = QComboBox()
            for t, v in [("3 months", 90), ("6 months", 180), ("1 year", 365), ("2 years", 730)]:
                self.f_days.addItem(t, v)
            self.f_days.setCurrentIndex(1)
            self.f_min = QComboBox()
            for t, v in [("10 MB", 10), ("50 MB", 50), ("100 MB", 100), ("500 MB", 500)]:
                self.f_min.addItem(t, v * 1024 ** 2)
            self.f_min.setCurrentIndex(1)
            self.f_dl = QCheckBox("Only Downloads")
            tb.addWidget(label("Not used for", "Muted"))
            tb.addWidget(self.f_days)
            tb.addWidget(label("At least", "Muted"))
            tb.addWidget(self.f_min)
            tb.addWidget(self.f_dl)
            self.f_days.currentIndexChanged.connect(self.refilter)
            self.f_dl.toggled.connect(self.refilter)
        self.f_min.currentIndexChanged.connect(self.refilter)
        self.f_imp = QComboBox()
        self.f_imp.addItem("Any impact", None)
        self.f_imp.addItem("Safe only", {"safe"})
        self.f_imp.addItem("Hide risky", {"safe", "caution"})
        self.f_imp.addItem("Risky only", {"risky"})
        self.f_imp.currentIndexChanged.connect(self.refilter)
        tb.addWidget(label("Impact", "Muted"))
        tb.addWidget(self.f_imp)
        tb.addSpacing(8)
        tb.addWidget(button("Select all", "link", lambda: self.model.set_checked_rows(self.model.rows, True) or self.update_selection()))
        tb.addStretch(1)
        self.f_q = QLineEdit()
        self.f_q.setPlaceholderText("Filter by name or folder")
        self.f_q.setClearButtonEnabled(True)
        self.f_q.setMinimumWidth(240)
        self.f_q.textChanged.connect(self.refilter)
        tb.addWidget(self.f_q)
        self.lay.addLayout(tb)

        self.only = None
        self.only_text = label("", "Muted")
        self.only_row = QWidget()
        self.only_row.setLayout(hbox(self.only_text, button("Show all files", "link", lambda: self.show_only(None)), "stretch"))
        self.only_row.hide()
        self.lay.addWidget(self.only_row)

        self.model = FileModel()
        if kind == "old":
            self.model.sort_key = ("used", False)
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(5 if kind == "large" else 4, Qt.DescendingOrder if kind == "large" else Qt.AscendingOrder)
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(34)
        self.view.setShowGrid(False)
        self.view.setWordWrap(False)
        self.view.setTextElideMode(Qt.ElideMiddle)
        h = self.view.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.setHighlightSections(False)
        self.view.setColumnWidth(0, 280)
        self.view.setColumnWidth(1, 118)
        self.view.setColumnWidth(3, 105)
        self.view.setColumnWidth(4, 115)
        self.view.setColumnWidth(5, 90)
        self.view.clicked.connect(lambda idx: idx.column() == 1 and self.show_info(self.model.rows[idx.row()]))
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._menu)
        self.view.doubleClicked.connect(lambda idx: self.reveal(self.model.rows[idx.row()]))
        self.view.installEventFilter(self)
        self.model.dataChanged.connect(lambda *_: self.update_selection())
        self.empty = label("Click Scan to look through your drives. A full scan can take a few minutes.", "Sub")
        self.empty.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.empty, 1)
        self.lay.addWidget(self.view, 1)
        self.view.hide()
        self.add_action_bar("Remove…")
        self.sel_btn.clicked.connect(self.delete)
        self.sel_clear.clicked.connect(lambda: self.model.set_checked_rows(list(self._all_checked_rows()), False) or self.update_selection())

    def eventFilter(self, obj, ev):
        # Space toggles the check box of every selected row.
        from PySide6.QtCore import QEvent
        if obj is self.view and ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Space:
            rows = [self.model.rows[i.row()] for i in self.view.selectionModel().selectedRows()]
            if rows:
                on = not all(r["id"] in self.model.checked for r in rows)
                self.model.set_checked_rows(rows, on)
                self.update_selection()
                return True
        return super().eventFilter(obj, ev)

    def _scope_changed(self):
        if self.scope.currentData() == "__pick":
            path = QFileDialog.getExistingDirectory(self, "Choose a folder to scan")
            if not path:
                self.scope.setCurrentIndex(0)
                return
            path = os.path.normpath(path)
            self.scope.insertItem(self.scope.count() - 1, path, path)
            self.scope.setCurrentIndex(self.scope.count() - 2)
            self.win.scan_storage()

    def fill_scope(self, drives):
        self.scope.clear()
        self.scope.addItem("All local drives", "")
        for d in drives:
            self.scope.addItem(f"{d['root'][:2]} only" + (" (cloud drive)" if d["virtual"] else ""), d["root"])
        self.scope.addItem("Choose a folder…", "__pick")

    def _menu(self, pos):
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        r = self.model.rows[idx.row()]
        m = QMenu(self)
        m.addAction(QAction("What happens if I delete this?", m, triggered=lambda: self.show_info(r)))
        m.addAction(QAction("Show in File Explorer", m, triggered=lambda: self.reveal(r)))
        rows = [self.model.rows[i.row()] for i in self.view.selectionModel().selectedRows()] or [r]
        m.addAction(QAction(f"Check {len(rows)} selected", m, triggered=lambda: (self.model.set_checked_rows(rows, True), self.update_selection())))
        m.addAction(QAction(f"Uncheck {len(rows)} selected", m, triggered=lambda: (self.model.set_checked_rows(rows, False), self.update_selection())))
        m.exec(self.view.viewport().mapToGlobal(pos))

    def reveal(self, r):
        engine.reveal(r["id"])

    def show_info(self, r):
        im = r["impact"]
        facts = []
        if im.get("owner"):
            facts.append(("Belongs to", im["owner"]))
        facts += [("Size", fmt(r["size"])), ("Type", r["type"] + (f"  (.{r['ext']})" if r["ext"] else "")),
                  ("Modified", date(r["mtime"])), ("Last opened", date(r["atime"]))]
        InfoDialog(self, r["name"], im, facts, path=r["path"], live=engine.file_status(r["id"]),
                   reveal=lambda: self.reveal(r)).exec()

    def on_scan_started(self):
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Scanning…")
        self.progress.start(busy=True)

    def on_progress(self, p):
        if p.get("files"):
            self.progress.set(f"{p['files']:,} files  ·  {fmt(p['bytes'])}  ·  {p.get('current', '')}")

    def on_scan_done(self):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan again")
        self.progress.hide()
        data = self.win.storage
        if not data:
            return
        self.model.checked.clear()
        self.only = None
        self.only_row.hide()
        if self.kind == "large":
            self.typebar.set_types(data["types"])
            parts = [f'<span style="color:{TYPE_COLORS.get(t["type"])}">&#9632;</span> {t["type"]} <b>{fmt(t["size"])}</b>'
                     for t in data["types"] if t["size"] > 0]
            self.legend.setText("&nbsp;&nbsp;&nbsp;".join(parts) + f"&nbsp;&nbsp;&nbsp;·&nbsp; {data['files']:,} files scanned")
            self.typebar.show()
            self.legend.show()
            cur = self.f_type.currentText()
            self.f_type.blockSignals(True)
            self.f_type.clear()
            self.f_type.addItem("All types")
            for t in sorted({i["type"] for i in data["items"]}):
                self.f_type.addItem(t)
            self.f_type.setCurrentText(cur)
            self.f_type.blockSignals(False)
        self.empty.hide()
        self.view.show()
        self.refilter()

    def show_only(self, ids, what=""):
        """Limit the list to these files whatever the other filters say (used by the Suggestions page)."""
        self.only = ids
        self.only_text.setText(f"Showing {what}.")
        self.only_row.setVisible(ids is not None)
        self.model.checked.clear()
        self.refilter()

    def show_stale(self):
        self.show_only(None)
        self.f_days.setCurrentIndex(2)
        self.f_min.setCurrentIndex(2)
        self.f_imp.setCurrentIndex(2)

    def filtered(self):
        data = self.win.storage
        if not data:
            return []
        q = self.f_q.text().lower().strip()
        if self.only is not None:
            return [i for i in data["items"] if i["id"] in self.only and (not q or q in i["path"].lower())]
        mn = self.f_min.currentData()
        items = data["items"]
        lv = self.f_imp.currentData()
        if lv:
            items = [i for i in items if i["impact"]["level"] in lv]
        if self.kind == "large":
            t = self.f_type.currentText()
            return [i for i in items if i["size"] >= mn and (t == "All types" or i["type"] == t)
                    and (not q or q in i["path"].lower())]
        cutoff = time.time() - self.f_days.currentData() * DAY
        dl = self.f_dl.isChecked()
        return [i for i in items if i["used"] < cutoff and i["size"] >= mn and (not q or q in i["path"].lower())
                and (not dl or "\\downloads\\" in i["path"].lower())]

    def refilter(self):
        if not self.win.storage:
            return
        rows = self.filtered()
        self.model.set_rows(rows)
        total = sum(r["size"] for r in rows)
        self.win.set_badge(self.kind, fmt(total))
        self.win.overview.card_status[self.kind].setText(f"{len(rows):,} files  ·  {fmt(total)}")
        self.update_selection()

    def _all_checked_rows(self):
        ids = self.model.checked
        return [i for i in (self.win.storage or {}).get("items", []) if i["id"] in ids]

    def update_selection(self):
        rows = self._all_checked_rows()
        size = sum(r["size"] for r in rows)
        self.sel_label.setText(f"{len(rows):,} file{'s' if len(rows) != 1 else ''} selected  ·  {fmt(size)}"
                               if rows else "Nothing selected  ·  tick files to remove them (Space toggles selected rows)")
        self.sel_btn.setEnabled(bool(rows))

    def delete(self):
        rows = self._all_checked_rows()
        size = sum(r["size"] for r in rows)
        risky = [r for r in rows if r["impact"]["level"] == "risky"]
        check = [r for r in rows if r["impact"]["level"] == "caution"]
        picked = {r["id"] for r in rows}
        every = [g for g in self.win.copies if all(x in picked for x in g)]
        mode = ConfirmDialog(
            self, f"Remove {len(rows):,} file{'s' if len(rows) != 1 else ''} ({fmt(size)})?",
            "Review the list below. These are your own files, so make sure you no longer need them.",
            [(r["path"], fmt(r["size"])) for r in rows],
            warn=(f"{len(risky)} risky file(s): deleting them may break a program, game, virtual machine or "
                  "database. " if risky else "") +
                 (f"{len(check)} file(s) marked “Check first”. " if check else "") +
                 ("Click the Impact column for details on each file. " if risky or check else "") +
                 (f"You selected every copy of {len(every)} file(s), so none is left." if every else ""),
            mode=True, ok_text="Remove files",
            ack=f"I understand {len(risky)} risky file(s) may break software" if risky else "").ask()
        if not mode:
            return
        self.win.delete_files(rows, mode == "recycle", self)


class AppsPage(Page):
    COLS = ["Program", "Impact", "Publisher", "Size", "Installed", "Last used"]

    def __init__(self, win):
        super().__init__(win, "Unused apps", "Installed programs and when you last ran them. Uninstalling opens the "
                                             "program's own uninstaller, so you can still cancel there.")
        self.scan_btn = button("Scan", "primary", self.scan)
        self.head_actions.addWidget(self.scan_btn)
        self.progress = ProgressRow()
        self.lay.addWidget(self.progress)
        self.f_show = QComboBox()
        self.f_show.addItem("Not used in 3+ months", "unused")
        self.f_show.addItem("All programs", "all")
        self.f_show.currentIndexChanged.connect(self.render)
        self.f_q = QLineEdit()
        self.f_q.setPlaceholderText("Filter by name or publisher")
        self.f_q.setClearButtonEnabled(True)
        self.f_q.setMinimumWidth(240)
        self.f_q.textChanged.connect(self.render)
        self.hint = label("", "Muted")
        self.lay.addLayout(hbox(label("Show", "Muted"), self.f_show, self.hint, "stretch", self.f_q, spacing=10))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSortingEnabled(True)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setHighlightSections(False)
        for i, w in enumerate([0, 118, 200, 95, 115, 140]):
            if w:
                self.table.setColumnWidth(i, w)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        self.table.doubleClicked.connect(lambda idx: idx.column() != 1 and self.uninstall())
        self.table.cellClicked.connect(lambda row, col: col == 1 and self.show_info(row))
        self.empty = label("Click Scan to list installed programs.", "Sub")
        self.empty.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.empty, 1)
        self.lay.addWidget(self.table, 1)
        self.table.hide()
        self.add_action_bar("Uninstall…")
        self.sel_clear.hide()
        self.sel_btn.clicked.connect(self.uninstall)
        self.data = None

    def scan(self):
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=True)
        self.runner = JobRunner(self, "apps_scan", apps.scan_apps)
        self.runner.progress.connect(lambda p: p and self.progress.set(f"{p.get('count', 0)} programs  ·  {p.get('label', '')}"))
        self.runner.finished.connect(self._scanned)

    def _scanned(self, job):
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("Scan again")
        self.progress.hide()
        if job.status == "error":
            return self.win.toast("Scan failed", job.error, True)
        self.load(job.result)

    def load(self, data):
        self.data = data
        self.scan_btn.setText("Scan again")
        self.hint.setText("" if self.data["prefetch"] else "Tip: run as administrator for more accurate “last used” dates.")
        self.empty.hide()
        self.table.show()
        self.render()

    def _unused(self, a):
        return not a["runtime"] and (a["last_used"] or a["installed"] or 0) < time.time() - 90 * DAY

    def render(self):
        if not self.data:
            return
        q = self.f_q.text().lower().strip()
        items = self.data["items"]
        unused = [a for a in items if self._unused(a)]
        if self.f_show.currentData() == "unused":
            items = unused
        if q:
            items = [a for a in items if q in (a["name"] + " " + a["publisher"]).lower()]
        self.win.set_badge("apps", str(len(unused)) if unused else "")
        self.win.overview.card_status["apps"].setText(f"{len(unused)} not used in 3+ months")
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(items))
        for row, a in enumerate(items):
            name = a["name"]
            a["impact"] = imp = app_impact(a)
            cells = [(name, a["name"].lower()), (SHORT[imp["level"]], LEVEL_RANK[imp["level"]]),
                     (a["publisher"] or "Unknown", (a["publisher"] or "").lower()),
                     (fmt(a["size"]), a["size"] or 0), (date(a["installed"]), a["installed"] or 0),
                     (ago(a["last_used"]), a["last_used"] or 0)]
            for col, (text, key) in enumerate(cells):
                it = SortItem(text, key)
                if col == 0:
                    it.setData(Qt.UserRole + 1, a["id"])
                    it.setToolTip(f"{a['name']}\n{a['version']}\n{a['location'] or ''}")
                if col == 1:
                    it.setIcon(QIcon(level_pixmap(imp["level"])))
                    it.setForeground(level_color(imp["level"]))
                    it.setToolTip(imp["title"] + "\n\nClick for details: what uninstalling it does.")
                if col == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if col in (2, 4, 5):
                    it.setForeground(QColor(C["muted"]))
                if col == 5:
                    it.setToolTip(f"From {a['last_used_source']}" if a["last_used_source"] else "No usage record found")
                    if a["last_used"] and a["last_used"] < time.time() - 365 * DAY:
                        it.setForeground(QColor(C["warn"]))
                self.table.setItem(row, col, it)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(5, Qt.AscendingOrder)
        self._sel_changed()

    def show_info(self, row):
        aid = self.table.item(row, 0).data(Qt.UserRole + 1)
        a = next(x for x in self.data["items"] if x["id"] == aid)
        facts = [("Publisher", a["publisher"] or "Unknown"), ("Version", a["version"] or "—"),
                 ("Size", fmt(a["size"])), ("Installed", date(a["installed"])),
                 ("Last used", ago(a["last_used"]) + (f"  (from {a['last_used_source']})" if a["last_used_source"] else "")),
                 ("Location", a["location"] or "Unknown")]
        InfoDialog(self, a["name"], a["impact"], facts, action="uninstall it").exec()

    def _current(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        aid = self.table.item(rows[0].row(), 0).data(Qt.UserRole + 1)
        return next((a for a in self.data["items"] if a["id"] == aid), None)

    def _sel_changed(self):
        a = self._current()
        self.sel_label.setText(f"{a['name']}  ·  {fmt(a['size'])}" if a else "Select a program to uninstall it")
        self.sel_btn.setEnabled(bool(a))

    def uninstall(self):
        a = self._current()
        if not a:
            return
        warn = "This is a shared component. Other programs may stop working without it." if a["runtime"] else ""
        ack = "I understand other programs may stop working" if a["runtime"] else ""
        if not ConfirmDialog(self, f"Uninstall {a['name']}?",
                             f"This opens {a['name']}'s own uninstaller. Follow its steps to finish; you can still cancel there.",
                             [(a["location"] or "Install folder unknown", fmt(a["size"]))], warn=warn,
                             ok_text="Open uninstaller", ack=ack).ask():
            return
        ok, msg = apps.uninstall(a["id"])
        self.win.toast("Uninstaller opened" if ok else "Could not uninstall", msg, not ok)


class SortItem(QTableWidgetItem):
    def __init__(self, text, key):
        super().__init__(text)
        self.key = key

    def __lt__(self, other):
        return self.key < getattr(other, "key", 0)


# ---------------------------------------------------------------- main window

class NavButton(QPushButton):
    def __init__(self, key, text):
        super().__init__()
        self.key = key
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(38)
        self.ic = QLabel()
        self.tx = QLabel(text)
        self.badge = QLabel("")
        for w in (self.ic, self.tx, self.badge):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setLayout(hbox(self.ic, self.tx, "stretch", self.badge, spacing=10, margins=(10, 0, 10, 0)))
        self.toggled.connect(self._paint)
        self._paint(False)

    def _paint(self, on):
        col = C["accent"] if on else C["muted"]
        self.ic.setPixmap(svg_pixmap(self.key, col, 18))
        self.tx.setStyleSheet(f"color: {C['accent'] if on else C['text']}; font-weight: {600 if on else 500};")
        self.badge.setStyleSheet(f"color: {col}; font-size: 9pt; font-weight: 600;")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clean Buster")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(980, 640)
        self.freed = 0
        self.storage = None
        self.storage_runner = None
        self.copies = []  # groups of ids with identical content, see set_copies()

        root = QWidget()
        root.setObjectName("Main")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 16)
        sl.setSpacing(3)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(34, 34))
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("Clean Buster", "Brand"))
        brand.addWidget(label("PC cleaner", "Muted"))
        sl.addLayout(hbox(logo, brand, "stretch", spacing=10, margins=(6, 0, 0, 18)))

        self.stack = QStackedWidget()
        self.overview = OverviewPage(self)
        self.junk = JunkPage(self)
        self.large = FilesPage(self, "large")
        self.old = FilesPage(self, "old")
        self.apps = AppsPage(self)
        from cleanbuster.pages import MemoryPage, SuggestPage  # they build on the widgets in this file
        self.memory = MemoryPage(self)
        self.suggest = SuggestPage(self)
        self.pages = {"overview": self.overview, "junk": self.junk, "large": self.large, "old": self.old, "apps": self.apps,
                      "memory": self.memory, "suggest": self.suggest}
        self.navs = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in [("overview", "Overview"), ("suggest", "Suggestions"), ("junk", "Junk files"), ("large", "Large files"),
                          ("old", "Unused files"), ("apps", "Unused apps"), ("memory", "Memory")]:
            nb = NavButton(key, text)
            nb.clicked.connect(lambda _=False, k=key: self.go(k))
            group.addButton(nb)
            sl.addWidget(nb)
            self.navs[key] = nb
            self.stack.addWidget(self.pages[key])
        sl.addStretch(1)
        self.admin_lbl = label("", "Muted")
        sl.addWidget(self.admin_lbl)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {C['line']};")
        sl.addSpacing(8)
        sl.addWidget(line)
        sl.addSpacing(8)
        sl.addWidget(label("Freed this session", "Muted"))
        self.freed_lbl = label("0 B", "Freed")
        sl.addWidget(self.freed_lbl)
        sl.addWidget(label(f"v{__version__}", "Muted"))

        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.toast_w = Toast(root)
        self.large.fill_scope(engine.fixed_drives())
        admin = engine.is_admin()
        self.admin_lbl.setText(("●  Administrator mode" if admin else "○  Standard user mode"))
        self.go("overview")

    # navigation
    def go(self, key, autoscan=False):
        self.navs[key].setChecked(True)
        self.stack.setCurrentWidget(self.pages[key])
        if key == "memory" and not self.memory.data:
            self.memory.scan()
        if autoscan:
            if key == "junk" and not self.junk.data:
                self.junk.scan()
            elif key in ("large", "old") and not self.storage and not self.storage_runner:
                self.scan_storage()
            elif key == "apps" and not self.apps.data:
                self.apps.scan()
            elif key == "suggest" and not self.suggest.data:
                self.suggest.scan()

    def busy(self):
        """A disk scan or cleaning job is running."""
        return bool(self.junk.runner or self.storage_runner or self.suggest.runner)

    def set_copies(self, groups):
        """Remember which files are exact copies of each other and number the sets."""
        self.copies = groups
        numbers = {x: n for n, g in enumerate(groups, 1) for x in g}
        for i in self.storage["items"]:
            i["copy"] = numbers.get(i["id"], 0)

    def load_results(self, data):
        """Hand the results of "Analyze my PC" to the pages that show them."""
        self.storage = data["storage"]
        self.copies = []
        self.junk.load(data["junk"])
        self.apps.load(data["apps"])
        self.memory.load(data["memory"])
        for p in (self.large, self.old):
            p.on_scan_done()

    def set_badge(self, key, text):
        self.navs[key].badge.setText(text)

    def toast(self, title, body="", err=False):
        self.toast_w.show_msg(title, body, err)

    def add_freed(self, n):
        self.freed += n
        self.freed_lbl.setText(fmt(self.freed))

    # storage scan shared by Large + Unused pages
    def scan_storage(self):
        if self.busy():
            return self.toast("Another scan is running", "Wait until it is finished, then try again.", True)
        scope = self.large.scope.currentData()
        roots = [scope] if scope and scope != "__pick" else \
            [d["root"] for d in engine.fixed_drives() if not d["virtual"]]
        for p in (self.large, self.old):
            p.on_scan_started()
        self.storage_runner = JobRunner(self, "files_scan", engine.scan_storage, roots)
        self.storage_runner.progress.connect(lambda pr: [p.on_progress(pr) for p in (self.large, self.old)])
        self.storage_runner.finished.connect(self._storage_done)

    def cancel_storage(self):
        if self.storage_runner:
            self.storage_runner.cancel()

    def _storage_done(self, job):
        self.storage_runner = None
        if job.status == "error":
            self.toast("Scan failed", job.error, True)
        else:
            self.storage = job.result
            self.copies = []
            if job.status == "cancelled":
                self.toast("Scan stopped", "Showing what was found so far.")
        for p in (self.large, self.old):
            p.on_scan_done()

    def delete_files(self, rows, recycle, page):
        page.sel_btn.setEnabled(False)
        page.progress.start(busy=False)
        runner = JobRunner(self, "files_delete", engine.delete_files, [r["id"] for r in rows], recycle)
        runner.progress.connect(lambda p: p and page.progress.set(f"Removing {p.get('step', 0)} of {p.get('total', 0)}…",
                                                                  p.get("step"), p.get("total")))

        def done(job):
            page.progress.hide()
            if job.status == "error":
                return self.toast("Delete failed", job.error, True)
            r = job.result
            gone = set(r["done"])
            self.copies = [[x for x in g if x not in gone] for g in self.copies]
            self.copies = [g for g in self.copies if len(g) > 1]
            self.storage["items"] = [i for i in self.storage["items"] if i["id"] not in gone]
            for p in (self.large, self.old):
                p.model.checked -= gone
                p.refilter()
            if not recycle:
                self.add_freed(r["freed"])
            msg = "Empty the Recycle Bin (Junk files) to free the space." if recycle else ""
            if r["failed"]:
                msg += f" {len(r['failed'])} could not be removed (in use or protected)."
            self.toast(f"Moved {len(r['done'])} file(s) to the Recycle Bin" if recycle
                       else f"Deleted {len(r['done'])} file(s), freed {fmt(r['freed'])}", msg.strip(),
                       bool(r["failed"]) and not r["done"])
            self.overview.refresh()

        runner.finished.connect(done)
        self._delete_runner = runner

    def elevate(self):
        if getattr(sys, "frozen", False):
            exe, args, cwd = sys.executable, "", os.path.dirname(sys.executable)
        else:
            app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            exe = sys.executable.replace("python.exe", "pythonw.exe")
            if not os.path.isfile(exe):
                exe = sys.executable
            args, cwd = f'"{os.path.join(app_dir, "CleanBuster.pyw")}"', app_dir
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, args or None, cwd, 1)
        if rc > 32:
            QApplication.quit()
        else:
            self.toast("Not restarted", "Administrator permission was declined.", True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            self.toast_w.place()


def main():
    if sys.platform != "win32":
        sys.exit("Clean Buster runs on Windows only.")
    try:  # own taskbar icon instead of python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CleanBusterProject.CleanBuster")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName("Clean Buster")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
