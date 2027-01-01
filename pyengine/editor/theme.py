"""The editor's look: a calm dark theme. Projects themselves always use the light palette, so
the Design view and the running app look the same."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QTabWidget, QToolBar,
                               QToolButton, QVBoxLayout, QWidget)

ACCENT, ERROR, MUTED = "#3d8bfd", "#ff6b6b", "#8b93a1"

_COLORS = {
    QPalette.Window: "#24272e", QPalette.WindowText: "#e3e6eb", QPalette.Base: "#1b1d22",
    QPalette.AlternateBase: "#22252b", QPalette.Text: "#e3e6eb", QPalette.Button: "#30343d",
    QPalette.ButtonText: "#e3e6eb", QPalette.ToolTipBase: "#30343d",
    QPalette.ToolTipText: "#e3e6eb", QPalette.Highlight: "#2f6fd0",
    QPalette.HighlightedText: "#ffffff", QPalette.PlaceholderText: MUTED,
    QPalette.Link: ACCENT, QPalette.Light: "#3a3f49", QPalette.Midlight: "#343842",
    QPalette.Mid: "#2a2d35", QPalette.Dark: "#17181c", QPalette.Shadow: "#000000",
}

# Style sheets go only on widgets with nothing rebuilt inside them: a sheet on a parent stops
# the palette reaching panels created later.
TOOLBAR_STYLE = """
QToolBar { background: #1f2228; border: 0; margin: 0; padding: 0; spacing: 0; }
QToolButton { padding: 4px 9px; border-radius: 4px; border: 0; color: #e3e6eb; }
QToolButton:disabled { color: #8b93a1; }
QToolBar::separator { background: #3a3f49; width: 1px; margin: 4px 6px; }
QToolButton:hover { background: #3a3f49; }
QToolButton:checked { background: #2f4a75; }
"""
TAB_STYLE = """
QTabBar { background: #1f2228; }
QTabBar::tab { padding: 7px 14px; background: #24272e; color: #e3e6eb;
               border-bottom: 2px solid transparent; }
QTabBar::tab:selected { border-bottom: 2px solid #3d8bfd; background: #2c3038; }
"""
SCROLL_STYLE = """
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle { background: #454b57; border-radius: 3px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 28px; }
QScrollBar::handle:horizontal { min-width: 28px; }
QScrollBar::handle:hover { background: #5a6170; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""
MENU_STYLE = """
QMenu { background: #2a2d35; color: #e3e6eb; border: 1px solid #454b57; padding: 4px; }
QMenu::item { padding: 5px 22px 5px 10px; border-radius: 4px; }
QMenu::item:selected { background: #2f6fd0; color: white; }
QMenu::item:disabled { color: #8b93a1; }
QMenu::icon { padding-left: 8px; }
QMenu::separator { height: 1px; background: #3a3f49; margin: 4px 6px; }
QToolTip { background: #30343d; color: #e3e6eb; border: 1px solid #454b57; padding: 3px; }
"""
# For the panels. It names every colour itself, so panels rebuilt later look the same.
PANEL_STYLE = SCROLL_STYLE + MENU_STYLE + """
QWidget { color: #e3e6eb; }
QWidget#list { background: #1b1d22; }
QWidget#page { background: #24272e; }
QLabel:disabled { color: #8b93a1; }
QPushButton#section { background: #2c3038; border: 0; border-top: 1px solid #1b1d22;
                      border-radius: 0; color: #c3c9d4; font-weight: 600; text-align: left;
                      padding: 5px 8px; }
QPushButton#section:hover { background: #343943; }
QLabel#letter { background: #343943; border: 1px solid #3a3f49; border-right: 0;
                border-top-left-radius: 4px; border-bottom-left-radius: 4px;
                font-size: 10px; font-weight: 700; }
QLineEdit[joined="true"] { border-top-left-radius: 0; border-bottom-left-radius: 0;
                           padding: 3px 1px 3px 3px; font-size: 12px; }
QToolButton { background: transparent; border: 0; border-radius: 3px; }
QToolButton:hover { background: #454b57; }
QScrollArea, QScrollArea > QWidget > QWidget { background: #24272e; border: 0; }
QTreeWidget, QListWidget, QPlainTextEdit { background: #1b1d22; border: 0; }
QTreeWidget::item, QListWidget::item { padding: 1px 0; }
QTreeWidget::item:hover, QListWidget::item:hover { background: #2a2e37; }
QTreeWidget::item:selected, QListWidget::item:selected { background: #2f6fd0; color: white; }
QLineEdit, QComboBox { background: #1b1d22; border: 1px solid #3a3f49; border-radius: 4px;
                       padding: 3px 6px; selection-background-color: #2f6fd0; }
QLineEdit:focus, QComboBox:focus { border-color: #3d8bfd; }
QComboBox QAbstractItemView { background: #1b1d22; selection-background-color: #2f6fd0; }
QPushButton { background: #343943; border: 1px solid #434955; border-radius: 4px;
              padding: 4px 10px; }
QPushButton:hover { background: #3d434f; }
QPushButton:pressed { background: #2a2e37; }
"""
# Buttons that float over the World view.
OVERLAY_STYLE = """
QFrame#overlay { background: rgba(28, 30, 36, 215); border: 1px solid #3a3f49;
                 border-radius: 6px; }
QToolButton { border: 0; border-radius: 4px; padding: 4px 6px; color: #e3e6eb; }
QToolButton:hover { background: #3a3f49; }
QToolButton:checked { background: #2f6fd0; }
"""
# Play and Stop, beside the toolbar's tabs.
CORNER_STYLE = """
QToolButton { background: #2c3038; border: 1px solid #3a3f49; border-radius: 4px;
              padding: 3px 0 3px 5px; color: #e3e6eb; }
QToolButton:hover { background: #3a3f49; }
QToolButton:disabled { color: #6b7280; background: transparent; border-color: #2c3038; }
"""
CLOSE_STYLE = """
QToolButton { border: 0; border-radius: 3px; color: #8b93a1; font-size: 15px; padding: 0; }
QToolButton:hover { background: #454b57; color: white; }
"""


def close_button(action, tip="Close"):
    button = QToolButton(text="×", toolTip=tip)
    button.setFixedSize(18, 18)
    button.setFocusPolicy(Qt.NoFocus)
    button.setStyleSheet(CLOSE_STYLE)
    button.clicked.connect(lambda _=False: action())
    return button


class Tabs(QTabWidget):
    """Tabs with a quiet close button; the first `fixed` ones have none."""

    def __init__(self, fixed):
        super().__init__()
        self.fixed = fixed
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)

    def tabInserted(self, index):
        super().tabInserted(index)
        if index >= self.fixed:
            page = self.widget(index)
            self.tabBar().setTabButton(
                index, self.tabBar().ButtonPosition.RightSide,
                close_button(lambda: self.tabCloseRequested.emit(self.indexOf(page))))


class _TitleBar(QWidget):
    """Takes no room while it is hidden, which a dock's own title does not manage."""

    def sizeHint(self):
        return super().sizeHint() if self.isVisibleTo(self.parentWidget()) else QSize(0, 0)

    minimumSizeHint = sizeHint


def _title_bar(dock):
    bar = _TitleBar()
    bar.setAttribute(Qt.WA_StyledBackground)
    bar.setStyleSheet("background: #1f2228;")
    row = QHBoxLayout(bar)
    row.setContentsMargins(10, 5, 6, 5)
    name = QLabel(dock.windowTitle())
    name.setStyleSheet("font-weight: 600; color: #c3c9d4;")
    row.addWidget(name, 1)
    row.addWidget(close_button(dock.close, "Hide this panel (View tab brings it back)"))
    return bar


def searchable(view, *above, look="list"):
    """A panel with a search box over the view."""
    panel = QWidget()
    panel.setObjectName(look)
    panel.setAttribute(Qt.WA_StyledBackground)
    column = QVBoxLayout(panel)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(4)
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(6, 4, 6, 0)
    row.addWidget(view.search)
    for widget in (*above, box, view):
        column.addWidget(widget, widget is view)
    return panel


def light_palette(app):
    return app.style().standardPalette()


def apply(window):
    """Style one editor window without changing what projects look like."""
    palette = QPalette()
    for role, color in _COLORS.items():
        palette.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor(MUTED))
    window.setPalette(palette)
    for bar in window.findChildren(QToolBar):
        bar.setStyleSheet(TOOLBAR_STYLE)
    window.tabs.tabBar().setStyleSheet(TAB_STYLE)
    for menu in window.findChildren(QMenu):
        menu.setStyleSheet(MENU_STYLE)
    for dock in window.docks.values():
        dock.setTitleBarWidget(_title_bar(dock))
        dock.widget().setStyleSheet(PANEL_STYLE)
        for frame in (dock.widget(), *dock.widget().findChildren(QFrame)):
            if isinstance(frame, QFrame):
                frame.setFrameShape(QFrame.NoFrame)
    window.menuBar().setStyleSheet(
        "QMenuBar { background: #1f2228; color: #e3e6eb; padding: 2px 4px; }"
        "QMenuBar::item { padding: 4px 9px; border-radius: 4px; background: transparent; }"
        "QMenuBar::item:selected { background: #3a3f49; }")
    window.statusBar().setStyleSheet("QStatusBar { background: #1f2228; }"
                                     "QStatusBar::item { border: 0; }"
                                     "QLabel { color: #8b93a1; padding: 0 8px; }")
