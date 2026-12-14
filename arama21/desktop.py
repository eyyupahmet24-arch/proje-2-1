"""Arama 2.1 Windows uygulaması."""

import argparse
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

from PySide6.QtCore import QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLineEdit, QMainWindow, QPlainTextEdit,
    QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from arama21.desktop_cards import CardList
from arama21.desktop_search import LIMITS, format_count, search
from arama21.desktop_style import STYLES, Selector, StartupScreen, application_icon, brand_mark, label
from arama21.desktop_trace import TracePanel
from arama21.ranking_cli import wiki_source_url
from arama21.wiki import SegmentedIndex
from arama21.wiki_thumbnails import load_thumbnail, thumbnail_links


MODES = (("Otomatik", "auto"), ("Boole sorgusu", "boolean"), ("Türkçe yorumla", "rules"))


class Thumbnails:
    def __init__(self, enabled):
        self.pool = ThreadPoolExecutor(max_workers=4) if enabled else None
        self.lookup = None
        self.links = OrderedDict()
        self.images = OrderedDict()
        self.fetches = {}

    def picture(self, page_id):
        return self.images.get(page_id)

    def source(self, page_id):
        entry = self.links.get(page_id)
        return entry[1] if entry else None

    def refresh(self, page_ids):
        if self.pool is None:
            return False
        if self.lookup and self.lookup[1].done():
            requested, future = self.lookup
            self.lookup = None
            try:
                returned = future.result()
            except (ValueError, OSError):
                returned = {}
            for page_id in requested:
                self.links[page_id] = returned.get(page_id)
            while len(self.links) > 512:
                self.links.popitem(last=False)

        changed = False
        for page_id, future in tuple(self.fetches.items()):
            if not future.done():
                continue
            del self.fetches[page_id]
            try:
                image = future.result()
                surface = QImage(image.tobytes(), image.width, image.height, image.width * 4, QImage.Format.Format_RGBA8888)
                self.images[page_id] = QPixmap.fromImage(surface.copy())
                changed = True
            except (ValueError, OSError):
                self.images[page_id] = None
            if len(self.images) > 128:
                self.images.popitem(last=False)

        missing = []
        for page_id in dict.fromkeys(page_ids):
            if page_id in self.images:
                self.images.move_to_end(page_id)
            elif page_id in self.links:
                if self.links[page_id] and page_id not in self.fetches and len(self.fetches) < 12:
                    self.fetches[page_id] = self.pool.submit(load_thumbnail, self.links[page_id][0])
            else:
                missing.append(page_id)
        if missing and self.lookup is None:
            self.lookup = missing, self.pool.submit(thumbnail_links, missing)
        return changed

    def close(self):
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)


class Desktop(QMainWindow):
    index_progress = Signal(int, int)

    def __init__(self, index_path, *, images=True, splash=True):
        super().__init__()
        self.setWindowTitle("Arama 2.1 · Türkçe Vikipedi")
        self.resize(1160, 825)
        self.setMinimumSize(820, 630)
        self.index = None
        self.demo = False
        self.run = None
        self.readers = set()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.thumbnails = Thumbnails(images)
        self.pages = QStackedWidget()
        self.results = CardList(self.thumbnails.picture)
        self.observed_results = CardList(self.thumbnails.picture, observe=True)
        for cards in (self.results, self.observed_results):
            cards.document_opened.connect(self.open_document)
        self.trace = TracePanel()
        self.splash = StartupScreen() if splash else None
        if self.splash:
            self.index_progress.connect(self.update_startup)
            self.splash.show()
        self.build_ui()

        self.image_timer = QTimer(self)
        self.image_timer.setInterval(140)
        self.image_timer.timeout.connect(self.update_images)
        if images:
            self.image_timer.start()
        self.task = self.worker.submit(SegmentedIndex, index_path, skips=True, on_shard=self.index_progress.emit)
        self.task_timer = QTimer(self)
        self.task_timer.setInterval(45)
        self.task_timer.timeout.connect(self.poll)
        self.task_timer.start()

    def build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        top = QHBoxLayout(header)
        top.setContentsMargins(27, 11, 27, 11)
        top.setSpacing(10)
        mark = label("")
        mark.setPixmap(brand_mark(33))
        top.addWidget(mark)
        top.addWidget(label("Arama 2.1", "brand"))
        top.addStretch()
        self.navigation = QButtonGroup(self)
        for number, name in enumerate(("Arama", "Adım adım gözlemleme")):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setObjectName("nav")
            self.navigation.addButton(button, number)
            top.addWidget(button)
        self.navigation.button(0).setChecked(True)
        self.navigation.idClicked.connect(self.pages.setCurrentIndex)
        top.addStretch()
        self.collection = label("Dizin açılıyor…", "collection")
        top.addWidget(self.collection)
        outer.addWidget(header)

        content = QVBoxLayout()
        content.setContentsMargins(26, 19, 26, 13)
        content.setSpacing(13)
        outer.addLayout(content, 1)
        panel = QFrame()
        panel.setObjectName("searchPanel")
        search_box = QVBoxLayout(panel)
        search_box.setContentsMargins(18, 14, 18, 17)
        search_box.setSpacing(9)
        search_box.addWidget(label("Türkçe Vikipedi’de ara", "pageTitle"))
        search_bar = QHBoxLayout()
        search_bar.setSpacing(9)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Konu, anahtar sözcük veya Boole sorgusu")
        self.query.setAccessibleName("Arama sorgusu")
        self.query.setObjectName("query")
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.submit)
        search_bar.addWidget(self.query, 1)
        self.mode = Selector()
        self.mode.setAccessibleName("Sorgu modu")
        for name, value in MODES:
            self.mode.addItem(name, value)
        search_bar.addWidget(self.mode)
        self.submit_button = QPushButton("Ara")
        self.submit_button.setObjectName("primary")
        self.submit_button.setEnabled(False)
        self.submit_button.clicked.connect(self.submit)
        search_bar.addWidget(self.submit_button)
        search_box.addLayout(search_bar)
        content.addWidget(panel)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(3, 0, 1, 0)
        self.summary = label("Bir sorgu girerek başla.", "summary")
        self.summary.setWordWrap(True)
        toolbar.addWidget(self.summary, 1)
        toolbar.addWidget(label("Sonuç sınırı", "hint"))
        self.limit = Selector()
        self.limit.setAccessibleName("Gösterilecek belge sayısı")
        for limit in LIMITS:
            self.limit.addItem(f"{limit} belge", limit)
        self.limit.currentIndexChanged.connect(self.change_limit)
        toolbar.addWidget(self.limit)
        content.addLayout(toolbar)

        self.result_page = QStackedWidget()
        self.result_page.addWidget(self.empty_results())
        self.result_page.addWidget(self.results)
        self.pages.addWidget(self.result_page)

        observed = QSplitter(Qt.Orientation.Vertical)
        observed.setChildrenCollapsible(False)
        observed.addWidget(self.trace)
        output = QVBoxLayout()
        output.setContentsMargins(0, 6, 0, 0)
        output.setSpacing(5)
        output.addWidget(label("Sıralanan belgeler", "sectionTitle"))
        output.addWidget(self.observed_results, 1)
        output_panel = QWidget()
        output_panel.setLayout(output)
        observed.addWidget(output_panel)
        observed.setSizes([380, 260])
        observed.setStretchFactor(0, 3)
        observed.setStretchFactor(1, 2)
        self.pages.addWidget(observed)
        content.addWidget(self.pages, 1)

    def empty_results(self):
        panel = QFrame()
        panel.setObjectName("empty")
        layout = QVBoxLayout(panel)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = label("")
        icon.setPixmap(brand_mark(60))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon)
        self.empty_title = label("Ne aramak istiyorsun?", "sectionTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_title)
        layout.addSpacing(5)
        self.examples = QWidget()
        row = QHBoxLayout(self.examples)
        row.setContentsMargins(0, 0, 0, 0)
        for example in ("güneş enerjisi", "güneş AND enerji", "NOT kömür"):
            button = QPushButton(example)
            button.clicked.connect(lambda _checked, text=example: self.use_example(text))
            row.addWidget(button)
        layout.addWidget(self.examples)
        return panel

    def use_example(self, text):
        self.query.setText(text)
        self.mode.setCurrentIndex(0)
        self.submit()

    def update_startup(self, current, total):
        if self.splash:
            self.splash.update_progress(current, total)

    def poll(self):
        if self.task is None or not self.task.done():
            return
        task, self.task = self.task, None
        if self.index is None:
            try:
                self.index = task.result()
            except (ValueError, OSError) as error:
                self.collection.setText("Dizin açılamadı")
                self.summary.setText(str(error))
                self.empty_title.setText("Arama dizini açılamadı")
                self.examples.hide()
            else:
                self.demo = self.index.manifest["build"].get("source") == "demo-wiki.xml.bz2"
                name = "Demo dizini" if self.demo else "Yerel dizin"
                self.collection.setText(f"{name} · {format_count(self.index.doc_count)} belge")
                if self.demo:
                    self.summary.setText("Bu demo yalnızca depodaki örnek belgelerde arar.")
                self.submit_button.setEnabled(True)
            self.show()
            self.query.setFocus()
            if self.splash:
                self.splash.finish(self)
                self.splash = None
            return

        self.submit_button.setEnabled(True)
        self.limit.setEnabled(True)
        try:
            self.run = task.result()
        except (ValueError, OSError) as error:
            self.summary.setText(str(error))
            self.empty_title.setText("Sorgu işlenemedi")
            self.trace.set_message(str(error))
            return
        total = self.run.ranked.count
        shown = len(self.run.documents)
        status = f"{format_count(total)} eşleşme · {shown} belge gösteriliyor" if total else "Eşleşen belge bulunamadı."
        if not total and self.demo:
            status = "Demo belgelerinde eşleşme yok. Örnek sorgu olarak güneş AND enerji yazabilirsin."
        self.summary.setText("\n".join((status, *self.run.notes)))
        self.empty_title.setText("Eşleşen belge bulunamadı")
        for cards in (self.results, self.observed_results):
            cards.set_documents(self.run.documents)
        self.result_page.setCurrentIndex(int(bool(shown)))
        self.trace.set_run(self.run)

    def submit(self, _checked=False):
        if self.index is not None and self.task is None:
            self.start_search(self.query.text(), self.mode.currentData())

    def change_limit(self):
        if self.run is not None and self.task is None:
            self.submit()

    def start_search(self, query, mode):
        self.run = None
        self.summary.setText("Sorgu işleniyor…")
        self.empty_title.setText("Belgeler aranıyor…")
        self.examples.hide()
        self.result_page.setCurrentIndex(0)
        self.results.set_documents(())
        self.observed_results.set_documents(())
        self.trace.set_message("Sorgu işleniyor…")
        self.submit_button.setEnabled(False)
        self.limit.setEnabled(False)
        self.task = self.worker.submit(search, self.index, query, mode, self.limit.currentData())

    def update_images(self):
        cards = self.results if self.pages.currentIndex() == 0 else self.observed_results
        if self.thumbnails.refresh(cards.visible_page_ids()):
            self.results.viewport().update()
            self.observed_results.viewport().update()

    def open_document(self, document):
        reader = QDialog(self)
        reader.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        reader.setWindowTitle(document.title)
        reader.resize(850, 690)
        layout = QVBoxLayout(reader)
        layout.setContentsMargins(23, 17, 23, 17)
        title = label(document.title, "pageTitle")
        title.setWordWrap(True)
        layout.addWidget(title)
        source_url = wiki_source_url(document)
        if source_url:
            credit = "Türkçe Vikipedi katkıda bulunanları · Temizlenmiş metin · CC BY-SA 4.0"
            if document.source_revision_id is not None:
                credit += f" · Revizyon {document.source_revision_id}"
            layout.addWidget(label(credit, "hint"))
        article = QPlainTextEdit(document.text or "Bu belgede dizinlenmiş metin yok.")
        article.setReadOnly(True)
        article.setObjectName("article")
        layout.addWidget(article, 1)
        actions = QHBoxLayout()
        for caption, url in (("Vikipedi’de aç", source_url),
                             ("Metin lisansı", "https://creativecommons.org/licenses/by-sa/4.0/" if source_url else None),
                             ("Görsel kaynağı", self.thumbnails.source(document.source_page_id))):
            if url:
                button = QPushButton(caption)
                button.clicked.connect(lambda _checked, link=url: QDesktopServices.openUrl(QUrl(link)))
                actions.addWidget(button)
        actions.addStretch()
        close = QPushButton("Kapat")
        close.clicked.connect(reader.close)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.readers.add(reader)
        reader.finished.connect(lambda _result: self.readers.discard(reader))
        reader.show()

    def closeEvent(self, event):
        if self.task is not None and not self.task.done():
            self.hide()
            QTimer.singleShot(100, self.close)
            event.ignore()
            return
        self.task_timer.stop()
        self.image_timer.stop()
        self.thumbnails.close()
        self.worker.shutdown(wait=False)
        if self.index is not None:
            self.index.__exit__(None, None, None)
        elif self.task is not None and self.task.exception() is None:
            self.task.result().__exit__(None, None, None)
        super().closeEvent(event)


def main():
    bundled = Path(__file__).resolve().parent / "data"
    local = Path(__file__).resolve().parent.parent / ".local/trwiki-2026-11-01/full-index"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=bundled if bundled.exists() else local)
    parser.add_argument("--no-images", action="store_true", help="Kart görsellerini ağdan yükleme")
    parser.add_argument("--smoke-output", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLES)
    app.setWindowIcon(application_icon())
    if args.smoke_output:
        with SegmentedIndex(args.index, skips=True) as index:
            run = search(index, "güneş AND enerji", "auto", 200)
            assert run.ranked.count == len(run.stats.trace.candidate_ids)
            assert run.ranked.count and run.documents
            args.smoke_output.write_text(
                f"{index.doc_count} belge, {run.ranked.count} eşleşme, {len(run.documents)} kart", encoding="utf-8",
            )
        return 0
    window = Desktop(args.index, images=not args.no_images)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
