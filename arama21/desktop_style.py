"""Arama 2.1 masaüstü renkleri, uygulama simgesi ve açılış görünümü."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QComboBox, QLabel, QSplashScreen


NAVY = "#15213c"
INK = "#15233e"
TEXT = "#354761"
MUTED = "#566982"
PAPER = "#ffffff"
BACKGROUND = "#eef2f8"
BORDER = "#d5deeb"
ACCENT = "#3459d8"


STYLES = f"""
QWidget {{ color: {INK}; font-family: 'Segoe UI'; font-size: 14px; }}
QMainWindow, QDialog, QWidget#root {{ background: {BACKGROUND}; }}
QFrame#header {{ background: {NAVY}; }}
QLabel#brand {{ color: white; font-size: 17px; font-weight: 700; }}
QLabel#collection {{ color: #d1dcf2; font-size: 12px; }}
QPushButton#nav {{ background: transparent; border: 1px solid transparent; color: #d1dcf2; }}
QPushButton#nav:hover {{ background: #243453; }}
QPushButton#nav:checked {{ background: #2c3b5b; color: white; border-color: #516488; }}
QPushButton#nav:focus {{ border-color: #9ab3ff; }}
QFrame#searchPanel, QFrame#inspector, QFrame#empty {{ background: {PAPER}; border: 1px solid {BORDER}; border-radius: 15px; }}
QLabel#pageTitle {{ font-size: 27px; font-weight: 700; }}
QLabel#sectionTitle {{ font-size: 17px; font-weight: 700; }}
QLabel#summary, QLabel#hint {{ color: {MUTED}; }}
QLabel#hint {{ font-size: 12px; }}
QLabel#error {{ color: #a12a39; }}
QLineEdit, QComboBox, QSpinBox {{ background: #f8faff; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 10px; min-height: 23px; }}
QLineEdit#query {{ font-size: 16px; padding: 9px 13px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox:drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{ background: white; color: {INK}; selection-background-color: #e8efff; selection-color: {INK}; }}
QPushButton {{ border: 1px solid {BORDER}; border-radius: 8px; padding: 7px 13px; background: white; font-weight: 600; }}
QPushButton:hover {{ background: #eef3ff; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #78879d; background: #edf1f7; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: 1px solid {ACCENT}; padding: 9px 22px; }}
QPushButton#primary:hover {{ background: #284abf; }}
QPushButton#primary:focus {{ border: 2px solid #172f8b; }}
QPushButton#primary:disabled {{ background: #a1aed2; border-color: #a1aed2; }}
QPushButton#step {{ color: {TEXT}; }}
QPushButton#step:checked {{ color: #2649c3; background: #e9efff; border-color: #a6baf5; }}
QListView {{ background: transparent; border: none; outline: none; }}
QTextBrowser, QPlainTextEdit {{ background: white; border: none; selection-background-color: #ccdcff; }}
QPlainTextEdit#article {{ border: 1px solid {BORDER}; border-radius: 12px; padding: 14px; font-size: 15px; }}
QSplitter::handle {{ background: {BORDER}; height: 3px; margin: 2px 16px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #a8b7cd; border: 3px solid {BACKGROUND}; border-radius: 6px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def label(text, name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget


class Selector(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(MUTED), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x, y = self.width() - 14, self.height() / 2
            painter.drawPolyline(QPolygonF([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]))


class StartupScreen(QSplashScreen):
    def __init__(self):
        super().__init__(paint_startup(540, 248))

    def update_progress(self, current, total):
        self.setPixmap(paint_startup(540, 248, current=current, total=total))

    def mousePressEvent(self, event):
        event.accept()


def font(size, weight=QFont.Weight.Normal, family="Segoe UI"):
    value = QFont(family)
    value.setPixelSize(size)
    value.setWeight(weight)
    return value


def brand_mark(size):
    image = QPixmap(size, size)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 64, size / 64)
        gradient = QLinearGradient(0, 0, 64, 64)
        gradient.setColorAt(0, QColor("#627ffa"))
        gradient.setColorAt(1, QColor("#2b4ac9"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(PAPER), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(QRectF(15, 14, 24, 24))
        painter.drawLine(QPointF(35, 35), QPointF(49, 49))
        painter.setPen(QPen(QColor("#a5d9ff"), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(22, 26), QPointF(32, 26))
        painter.drawLine(QPointF(27, 21), QPointF(27, 31))
    return image


def application_icon():
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        icon.addPixmap(brand_mark(size))
    return icon


def paint_startup(width, height, *, current=0, total=0):
    pixmap = QPixmap(width, height)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QLinearGradient(0, height, width, 0)
        background.setColorAt(0, QColor(NAVY))
        background.setColorAt(1, QColor("#263f76"))
        painter.fillRect(0, 0, width, height, background)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for radius in (80, 114, 148, 182):
            painter.setPen(QPen(QColor(158, 188, 255, 54), 1))
            painter.drawEllipse(QPointF(width - 12, 17), radius, radius)
        painter.drawPixmap(32, 30, brand_mark(48))
        painter.setPen(QColor(PAPER))
        painter.setFont(font(29, QFont.Weight.Bold))
        painter.drawText(31, 118, "Arama 2.1")
        painter.setFont(font(15))
        painter.setPen(QColor("#d0dcf5"))
        painter.drawText(32, 147, "Türkçe Vikipedi · Yerel arama")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#435576"))
        track = QRectF(32, height - 51, width - 64, 5)
        painter.drawRoundedRect(track, 2.5, 2.5)
        if total:
            painter.setBrush(QColor("#a1b6ff"))
            painter.drawRoundedRect(QRectF(track.x(), track.y(), track.width() * current / total, 5), 2.5, 2.5)
        painter.setPen(QColor("#d0dcf5"))
        painter.setFont(font(12))
        status = f"Dizin parçaları hazırlanıyor · {current} / {total}" if total else "Arama dizini açılıyor…"
        painter.drawText(32, height - 23, status)
    return pixmap
