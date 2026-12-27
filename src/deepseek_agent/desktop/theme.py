"""通用的原生控件配色，使用系统字体和 Qt 的 DPI 缩放。"""

import sys

from PySide6.QtGui import QFont, QPalette, QColor
from PySide6.QtWidgets import QApplication


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in {
        "Window": "#F4F7F6",
        "WindowText": "#172E2C",
        "Text": "#172E2C",
        "Base": "#FFFFFF",
        "AlternateBase": "#F4F7F6",
        "Button": "#FFFFFF",
        "ButtonText": "#172E2C",
        "Highlight": "#106757",
        "HighlightedText": "#FFFFFF",
        "PlaceholderText": "#697F79",
        "ToolTipBase": "#FFFFFF",
        "ToolTipText": "#172E2C",
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    font = QFont(app.font())
    # Asking macOS for Windows fonts forces an expensive font-alias lookup.
    if sys.platform == "win32":
        font.setFamilies(["Microsoft YaHei UI", "Microsoft YaHei", font.family()])
    elif sys.platform == "darwin":
        font.setFamilies(["PingFang SC", font.family()])
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet("""
        QToolTip { padding: 5px; background: white; border: 1px solid #D4E1DC; }
        QPushButton, QComboBox, QLineEdit, QSpinBox {
            background: white; border: 1px solid #D5E2DD; border-radius: 9px;
            padding: 8px 13px; color: #172E2C;
        }
        QComboBox { padding-right: 25px; }
        QComboBox::drop-down { border: none; width: 23px; }
        QPushButton:hover, QComboBox:hover { background: #E8F4EE; border-color: #9ABEB2; }
        QPushButton:pressed { background: #D4E9E1; }
        QPushButton#moreActions { padding-right: 26px; }
        QPushButton#moreActions::menu-indicator { subcontrol-position: center right; right: 8px; }
        QPushButton[primary="true"] { color: white; background: #106757; border-color: #106757; font-weight: 600; }
        QPushButton[primary="true"]:hover { background: #085746; }
        QPushButton[secondary="true"] { color: #106757; background: #E6F3ED; border-color: #E6F3ED; }
        QPushButton:disabled { color: #85998F; background: #F1F4F2; border-color: #E4EBE8; }
        QPushButton:focus, QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus { border-color: #3D9783; }
        QTextEdit, QPlainTextEdit, QTreeWidget, QListWidget, QTableWidget {
            border-radius: 11px; background: white; border: 1px solid #D8E3DE; padding: 6px;
        }
        QTreeWidget::item, QListWidget::item { padding: 6px; border-radius: 6px; }
        QTreeWidget::item:selected, QListWidget::item:selected { background: #DCEFE7; color: #0B604E; }
        QHeaderView::section { border: none; background: #EDF4F0; padding: 7px; color: #42625A; }
        QSplitter::handle { background: #DEE8E3; }
        QFrame#composer { background: white; border: 1px solid #CBDBD4; border-radius: 16px; }
        QFrame#saveNotice { background: #FFF6E5; border: 1px solid #EACB92; border-radius: 11px; }
        QLabel#saveMessage { color: #774813; font-weight: 600; }
        QPlainTextEdit#prompt { background: transparent; padding: 3px; border: none; }
        QLabel#muted { color: #54706A; font-size: 12px; }
        QLabel#mode { color: #106757; background: #DBEEE6; border-radius: 8px; padding: 6px 12px; font-weight: 600; }
        QLabel#title { font-size: 17px; font-weight: 600; }
        QLabel#hero { color: #123F35; font-size: 27px; font-weight: 600; }
        QLabel#eyebrow { color: #106757; font-size: 12px; font-weight: 600; letter-spacing: 2px; }
        QFrame#start { background: qlineargradient(x1:0, y1:0, x2:0.65, y2:1, stop:0 #E5F5EF, stop:0.66 #FFFFFF); border-radius: 18px; border: 1px solid #DCE8E2; }
        QPushButton#example { text-align: left; font-size: 14px; padding: 16px; color: #185646; }
        QMenu { padding: 5px; background: white; border: 1px solid #DCE8E2; }
        QMenu::item { padding: 7px 20px; }
        QMenu::item:selected { background: #E2F2EB; color: #106757; }
        QScrollBar:vertical { width: 10px; background: transparent; }
        QScrollBar::handle:vertical { background: #BBCEC5; min-height: 28px; border-radius: 5px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    """)
