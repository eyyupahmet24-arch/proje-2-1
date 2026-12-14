"""QListView yalnızca görünür belge kartlarını çizer."""

from dataclasses import dataclass

from PySide6.QtCore import QAbstractListModel, QModelIndex, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from .desktop_style import ACCENT, BORDER, INK, MUTED, PAPER, TEXT, font
from .index import Document
from .ranking import RankedHit


CARD_HEIGHT = 125


@dataclass(frozen=True, slots=True)
class Card:
    hit: RankedHit
    document: Document
    snippet: str


class CardModel(QAbstractListModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.cards = ()

    def set_documents(self, documents):
        self.beginResetModel()
        self.cards = tuple(Card(hit, doc, " ".join(doc.text.split())[:400]) for hit, doc in documents)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.cards)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return self.cards[index.row()].document.title
        return None


class CardDelegate(QStyledItemDelegate):
    def __init__(self, view, thumbnail, *, observe):
        super().__init__(view)
        self.thumbnail = thumbnail
        self.observe = observe
        self.title = font(17, QFont.Weight.Bold)
        self.description = font(14)
        self.metadata = font(12, QFont.Weight.DemiBold)

    def sizeHint(self, _options, _index):
        return QSize(240, CARD_HEIGHT)

    def paint(self, painter, option, index):
        card = index.model().cards[index.row()]
        document = card.document
        selected = bool(option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver))
        box = QRectF(option.rect).adjusted(1, 1, -3, -9)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#f8faff" if selected else PAPER))
        painter.setPen(QPen(QColor("#91a9ef" if selected else BORDER), 1))
        painter.drawRoundedRect(box, 13, 13)

        left = box.left() + 17
        center = box.center().y()
        image = self.thumbnail(document.source_page_id)
        if image is not None:
            bounds = QRectF(left, center - 43, 117, 86)
            painter.save()
            clip = QPainterPath()
            clip.addRoundedRect(bounds, 9, 9)
            painter.setClipPath(clip)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            ratio = max(bounds.width() / image.width(), bounds.height() / image.height())
            width, height = image.width() * ratio, image.height() * ratio
            target = QRectF(bounds.center().x() - width / 2, bounds.center().y() - height / 2, width, height)
            painter.drawPixmap(target, image, QRectF(image.rect()))
            painter.restore()
            left += 134

        width = int(box.right() - left - 45)
        right = box.right() - 22
        title_rect = QRectF(left, box.top() + 13, width, 24)
        self.draw_line(painter, title_rect, self.title, INK, document.title)
        snippet_rect = QRectF(left, box.top() + 41, width, 38)
        self.draw_snippet(painter, snippet_rect, card.snippet or "Bu belgede dizinlenmiş metin yok.")
        source = "Türkçe Vikipedi" if document.source_page_id or document.source_revision_id else "Yerel belge"
        revision = f" · Revizyon {document.source_revision_id}" if document.source_revision_id else ""
        details = f"{source}{revision}"
        if self.observe:
            score = f"BM25 {card.hit.score:.5f}" if card.hit.score is not None else "Boole sırası"
            details = f"#{index.row() + 1} · DocID {card.hit.doc_id} · {score} · {details}"
        self.draw_line(painter, QRectF(left, box.top() + 87, width, 17), self.metadata, MUTED, details)
        self.draw_line(painter, QRectF(right - 6, center - 12, 18, 24), self.title, ACCENT, "›")
        painter.restore()

    @staticmethod
    def draw_line(painter, rect, typeface, color, text):
        painter.setFont(typeface)
        painter.setPen(QColor(color))
        visible = QFontMetrics(typeface).elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
        painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, visible)

    def draw_snippet(self, painter, rect, snippet):
        metrics = QFontMetrics(self.description)
        first_line = []
        words = snippet.split()
        for position, word in enumerate(words):
            if first_line and metrics.horizontalAdvance(" ".join((*first_line, word))) > rect.width():
                break
            first_line.append(word)
        else:
            position = len(words)
        self.draw_line(painter, QRectF(rect.x(), rect.y(), rect.width(), 19),
                       self.description, TEXT, " ".join(first_line))
        self.draw_line(painter, QRectF(rect.x(), rect.y() + 18, rect.width(), 19),
                       self.description, TEXT, " ".join(words[position:]))


class CardList(QListView):
    document_opened = Signal(object)

    def __init__(self, thumbnail, *, observe=False):
        super().__init__()
        self.cards = CardModel(self)
        self.setModel(self.cards)
        self.setItemDelegate(CardDelegate(self, thumbnail, observe=observe))
        self.setUniformItemSizes(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.open_index)
        self.setAccessibleName("Sıralı belge kartları")

    def set_documents(self, documents):
        self.cards.set_documents(documents)
        self.scrollToTop()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.open_index(self.currentIndex())
            return
        super().keyPressEvent(event)

    def visible_page_ids(self):
        first = self.indexAt(QPoint(5, 2))
        count = self.viewport().height() // CARD_HEIGHT + 3
        start = first.row() if first.isValid() else 0
        return [card.document.source_page_id for card in self.cards.cards[start:start + count]
                if card.document.source_page_id]

    def open_index(self, index):
        if index.isValid():
            self.document_opened.emit(self.cards.cards[index.row()].document)
