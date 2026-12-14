"""Kurulum sihirbazı ve Windows simgesi için Arama 2.1 markası."""

from pathlib import Path
import sys

from PIL import Image
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from arama21.desktop_style import NAVY, PAPER, brand_mark, font


def build_assets(directory):
    directory.mkdir(parents=True, exist_ok=True)
    icon_png = directory / "icon.png"
    brand_mark(256).save(str(icon_png))
    with Image.open(icon_png) as icon:
        icon.save(directory / "Arama21.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

    banner = QPixmap(164, 314)
    with QPainter(banner) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = QLinearGradient(0, 314, 164, 0)
        tone.setColorAt(0, QColor(NAVY))
        tone.setColorAt(1, QColor("#324e85"))
        painter.fillRect(banner.rect(), tone)
        for radius in (35, 68, 101, 135):
            painter.setPen(QPen(QColor(148, 186, 255, 75), 1))
            painter.drawEllipse(QPointF(144, 48), radius, radius)
        painter.drawPixmap(20, 133, brand_mark(46))
        painter.setPen(QColor(PAPER))
        painter.setFont(font(21, QFont.Weight.Bold))
        painter.drawText(18, 224, "Arama 2.1")
        painter.setFont(font(12))
        painter.setPen(QColor("#cedbf6"))
        painter.drawText(19, 249, "Türkçe Vikipedi")
    banner.save(str(directory / "welcome.png"))

    small = QPixmap(55, 58)
    small.fill(QColor(PAPER))
    with QPainter(small) as painter:
        painter.drawPixmap(8, 9, brand_mark(39))
    small.save(str(directory / "wizard.png"))


if __name__ == "__main__":
    app = QApplication([sys.argv[0], "-platform", "windows"])
    build_assets(Path(sys.argv[1]))
