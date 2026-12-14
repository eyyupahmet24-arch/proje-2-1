"""Gözlem panelinde sorgu dönüşümü, DocID listeleri ve BM25 hesabı."""

from html import escape
from math import isqrt

from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFrame, QHBoxLayout, QPushButton, QSpinBox, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from .codec import encode_doc_ids
from .desktop_search import describe_expression, format_count as count
from .desktop_style import Selector, label
from .query_trace import format_expression
from .ranking import B, K1


PAGE_SIZE = 100
TRACE_STYLES = """
body { color: #354761; font-family: 'Segoe UI'; font-size: 14px; }
h2 { color: #15233e; font-size: 19px; margin-top: 0; margin-bottom: 7px; }
h3 { color: #213650; font-size: 15px; margin-top: 16px; margin-bottom: 5px; }
p { margin-top: 4px; margin-bottom: 8px; line-height: 130%; }
pre { color: #233e99; font-family: Consolas; background-color: #eef3ff; white-space: pre-wrap; }
code { color: #233e99; font-family: Consolas; }
th { background-color: #e9effa; color: #223959; text-align: left; }
td { background-color: #f5f8fe; }
"""


def html_table(headers, rows):
    header = "".join(f"<th>{escape(str(cell))}</th>" for cell in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<table width="100%" cellspacing="2" cellpadding="6"><tr>{header}</tr>{body}</table>'


def code(value):
    return f"<code>{escape(str(value))}</code>"


def show_ids(ids):
    return "[" + ", ".join(map(str, ids)) + "]"


def sample_text(sample):
    if sample.count and not sample.ids:
        return f"{count(sample.count)} ID · atlamalı akış"
    tail = " · ilk kimlikler" if sample.count > len(sample.ids) else ""
    return f"{count(sample.count)} ID{tail} {show_ids(sample.ids)}"


def transformation(run):
    names = {"text": "Serbest metin", "boolean": "Açık Boole", "rules": "Türkçe yorumlama"}
    body = f"<h2>Sorgu dönüşümü</h2><p>{names[run.mode]} · {run.preparation_ms:.2f} ms</p>"
    body += f"<h3>Yazılan metin</h3><p>{code(run.input)}</p>"
    if run.mode == "rules":
        body += f"<h3>Türkçe kuralların ürettiği ifade</h3><p>{code(run.query)}</p>"
    body += "<h3>Dizin çözümleyicisinin uyguladığı adımlar</h3>"
    if run.tokens:
        body += html_table(("Girdi", "Normalleştirme", "Dizin çıktısı", "İşlem"),
                           ((t.input, t.normalized, t.output, t.treatment) for t in run.tokens))
    if run.mode == "text":
        body += "<p>Tekrarlanan dizin terimleri bir kez alınır. Kalan terimler OR ile birleştirilir.</p>"
    else:
        body += "<p>Parantezler grubu belirler. Operatör önceliği NOT → AND → OR.</p>"
    body += f"<h3>Yürütülen ifade</h3><p>{code(format_expression(run.expression))}</p>"
    body += f"<h3>İfadenin anlamı</h3><p>{escape(describe_expression(run.expression))}</p>"
    body += "".join(f"<p>{escape(note)}</p>" for note in run.notes)
    return body


def set_steps(run, part_number):
    part = run.stats.trace.parts[part_number]
    body = (f"<h2>DocID işlemleri</h2><p>{count(run.collection_size)} belgeden "
            f"{count(run.ranked.count)} aday · {run.ranked.candidate_ms:.2f} ms</p>"
            f"<p>Koleksiyonda {count(run.stats.decoded_ids)} çözümleme, {count(run.stats.jumps)} atlama, "
            f"{count(run.stats.skipped_ids)} atlanan kimlik.</p>"
            f"<h3>Parça {part_number + 1}</h3><p>{count(part.size)} belge · {count(part.candidate_count)} aday · "
            f"{count(part.decoded)} çözümleme · {count(part.jumps)} atlama · {count(part.skipped)} atlanan kimlik</p>"
            f"<p>İşlemler artan yerel kimliklerle yürütülür. Koleksiyon DocID = {part.base} + yerel DocID.</p>")
    meanings = {
        "AND": "A ∩ B · iki işaretçi küçük kimliği ilerletir, eşit kimliği sonuca ekler.",
        "OR": "A ∪ B · küçük kimlik eklenir. Eşit kimlikte iki işaretçi ilerler.",
        "AND NOT": "A ∖ B · A’da olup B’de bulunmayan kimlikler korunur.",
        "NOT": "U ∖ B · parçanın bütün kimliklerinden B çıkarılır.",
    }
    for number, operation in enumerate(part.operations, 1):
        name = f"{operation.name} · {operation.term}" if operation.term else operation.name
        body += f"<h3>{number:02d} · {escape(name)}</h3>"
        if operation.name == "AND SIRASI":
            values = " → ".join(f"{term} ({count(size)})" for term, size in operation.order)
            body += (f"<p>Olumlu ifadeler tahmini boyuta göre, dışlamalar en sonda yürütülür.</p>"
                     f"<p>{code(values)}</p>")
            continue
        if operation.skipped_operands:
            body += f"<p>Ara küme boşaldı. Kalan {operation.skipped_operands} ifade okunmadı.</p>"
            continue
        if operation.name == "TERİM":
            body += f"<p>Terim sözlüğü → sıralı belge listesi · {escape(sample_text(operation.result))}</p>"
            ids = operation.result.ids
            if ids:
                gaps = [value - previous for value, previous in zip(ids, (0, *ids[:-1]), strict=True)]
                binary = encode_doc_ids(ids, "vb").hex(" ").upper()
                body += (f"<p>Gap {code(show_ids(gaps))} → VB {code(binary)}. Her fark önceki kimliğe eklenir. "
                         "Bir sayının son baytının üst biti 1’dir.</p>")
            continue

        body += f"<p>{escape(meanings[operation.name])}</p>"
        body += html_table(("Küme", "Boyut ve yerel DocID’ler"), (
            ("Sol girdi A / U", sample_text(operation.left)), ("Sağ girdi B", sample_text(operation.right)),
            ("Çıktı", sample_text(operation.result)),
        ))
        if operation.optimized:
            df = operation.right.count
            body += (f"<p>Atlama koşulu 2 × {operation.left.count} ≤ {df}. "
                     f"Aralık ⌊√{df}⌋ = {isqrt(df)} kayıt. Hedef DocID’yi aşmayan en ileri nokta seçilir.</p>")
            if operation.jumps:
                body += html_table(("Hedef", "Önceki ID", "Atlama ID", "Bayt ofseti", "Atlanan"), operation.jumps)
    if not part.operations:
        body += "<p>Aranabilir terim bulunamadı.</p>"
    return body


def candidate_page(run, page):
    ids = run.stats.trace.candidate_ids
    offset = (page - 1) * PAGE_SIZE
    visible = ids[offset:offset + PAGE_SIZE]
    if not visible:
        return "<h2>Aday kimlikleri</h2><p>Bu sorguda eşleşen DocID yok.</p>"
    grid = "\n".join("  ".join(f"{value:>7}" for value in visible[i:i + 10])
                     for i in range(0, len(visible), 10))
    return (f"<h2>Aday kimlikleri</h2><p>{count(len(ids))} eşleşmenin {count(offset + 1)}–"
            f"{count(offset + len(visible))} arası · artan koleksiyon DocID sırası</p>"
            f"<pre>{escape(grid)}</pre>")


def ranking_details(run, document_row):
    if not run.ranked.count:
        return "<h2>Sıralama</h2><p>Aday kümesi boş olduğu için puan hesaplanmadı.</p>"
    if run.ranked.ranking == "boolean":
        return ("<h2>Sıralama</h2><p>Sorguda pozitif terim yok. Belgeler artan koleksiyon DocID sırasıyla seçildi.</p>"
                f"<p>{count(run.ranked.count)} adaydan {len(run.documents)} belge gösteriliyor.</p>")

    trace = run.stats.trace
    avg = run.ranked.avgdl
    body = (f"<h2>BM25 sıralaması</h2><p>{count(run.ranked.count)} belge puanlandı · {run.ranked.ranking_ms:.2f} ms · "
            f"İlk {len(run.documents)} sonuç</p>"
            f"<p>k₁ = {K1} · b = {B} · N = {count(run.collection_size)} belge. "
            f"Ortalama uzunluk = {count(trace.total_tokens)} terim / {count(run.collection_size)} = {avg:.8f}</p>"
            "<p>TF bir belgedeki terim sıklığıdır. df terimi içeren koleksiyon belgesi sayısıdır.</p>"
            "<pre>IDF = ln(1 + (N − df + 0,5) / (df + 0,5))<br>"
            "uzunluk_düzeltmesi = (1 − b) + b × belge_uzunluğu / ortalama_uzunluk<br>"
            "katkı = IDF × TF × (k₁ + 1) / (TF + k₁ × uzunluk_düzeltmesi)<br>"
            "BM25 = pozitif eşleşen terimlerin katkılarının toplamı</pre>")
    body += html_table(("Pozitif terim", "df", "Koleksiyon IDF hesabı"), (
        (term, count(df), f"ln(1 + ({run.collection_size} − {df} + 0,5) / ({df} + 0,5)) = {idf:.8f}"
         if idf is not None else "Koleksiyonda eşleşme yok") for term, df, idf in trace.weights
    ))
    body += (f"<p>En iyi {run.limit} belge min-heap ile seçildi. {trace.heap_insertions} ilk ekleme, "
             f"{count(trace.heap_replacements)} değiştirme. Puan büyükten küçüğe, eşitlikte DocID küçükten büyüğe.</p>")
    hit, document = run.documents[document_row]
    explanation = hit.explanation
    body += (f'<h3><a name="score"></a>{document_row + 1}. {escape(document.title)} · DocID {hit.doc_id}</h3>'
             f"<p>Belge uzunluğu {explanation.document_length}. Düzeltme = "
             f"(1 − {B}) + {B} × {explanation.document_length} / {avg:.8f} = {explanation.length_norm:.8f}</p>")
    body += html_table(("Terim", "TF", "Katkı hesabı"), (
        (term.term, term.tf,
         f"{term.idf:.8f} × {term.tf} × ({K1} + 1) / ({term.tf} + {K1} × {explanation.length_norm:.8f}) = {term.score:.8f}")
        for term in explanation.terms
    ))
    total = " + ".join(f"{term.score:.8f}" for term in explanation.terms) or "0"
    return body + f"<p><strong>BM25 = {total} = {hit.score:.8f}</strong></p>"


class TracePanel(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("inspector")
        self.run = None
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 13, 14, 10)
        box.setSpacing(9)
        navigation = QHBoxLayout()
        self.steps = QButtonGroup(self)
        for position, name in enumerate(("Dönüşüm", "DocID işlemleri", "Aday kimlikleri", "BM25")):
            step = QPushButton(f"{position + 1:02d}  {name}")
            step.setObjectName("step")
            step.setCheckable(True)
            self.steps.addButton(step, position)
            navigation.addWidget(step)
        navigation.addStretch()
        self.steps.button(0).setChecked(True)
        self.steps.idClicked.connect(self.render)
        box.addLayout(navigation)

        self.control = QStackedWidget()
        self.control.addWidget(QWidget())
        self.part = Selector()
        self.part.setAccessibleName("Dizin parçası")
        self.part.currentIndexChanged.connect(self.render)
        self.control.addWidget(self.control_row("Dizin parçası", self.part))

        self.page = QSpinBox()
        self.page.setMinimum(1)
        self.page.setAccessibleName("Aday sayfası")
        self.page.valueChanged.connect(self.render)
        self.page_info = label("", "hint")
        self.previous_page = QPushButton("Önceki")
        self.next_page = QPushButton("Sonraki")
        self.previous_page.clicked.connect(self.page.stepDown)
        self.next_page.clicked.connect(self.page.stepUp)
        self.control.addWidget(self.control_row("Sayfa", self.page, self.page_info, self.previous_page, self.next_page))
        self.scored_document = Selector()
        self.scored_document.setMinimumContentsLength(23)
        self.scored_document.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scored_document.setAccessibleName("BM25 hesabı gösterilen belge")
        self.scored_document.currentIndexChanged.connect(self.render_document)
        self.control.addWidget(self.control_row("Belge hesabı", self.scored_document))
        box.addWidget(self.control)

        self.reader = QTextBrowser()
        self.reader.setAccessibleName("Sorgu yürütme ve hesaplama ayrıntıları")
        self.reader.document().setDefaultStyleSheet(TRACE_STYLES)
        box.addWidget(self.reader, 1)
        self.render()

    @staticmethod
    def control_row(name, *controls):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.addWidget(label(name, "hint"))
        for control in controls:
            layout.addWidget(control)
        layout.addStretch()
        return row

    def set_run(self, run):
        self.run = None
        self.part.clear()
        self.scored_document.clear()
        for number, part in enumerate(run.stats.trace.parts, 1):
            self.part.addItem(f"Parça {number:02d} · {count(part.candidate_count)} aday")
        first = next((i for i, part in enumerate(run.stats.trace.parts) if part.candidate_count), 0)
        self.part.setCurrentIndex(first)
        self.page.setValue(1)
        self.page.setMaximum(max(1, (run.ranked.count + PAGE_SIZE - 1) // PAGE_SIZE))
        self.page_info.setText(f"/ {count(self.page.maximum())}")
        for number, (hit, doc) in enumerate(run.documents, 1):
            self.scored_document.addItem(f"#{number} · {doc.title} · DocID {hit.doc_id}")
        self.run = run
        self.render()

    def set_message(self, message):
        self.run = None
        self.control.hide()
        self.reader.setPlainText(message)

    def render_document(self):
        self.render()
        if self.run is not None and self.steps.checkedId() == 3:
            self.reader.scrollToAnchor("score")

    def render(self, *_signal):
        if self.run is None:
            self.set_message("Aramadan sonra sorgu dönüşümü, DocID işlemleri ve puan hesabı burada görünür.")
            return
        step = self.steps.checkedId()
        self.control.setCurrentIndex(step)
        self.control.setVisible(step != 0 and (step != 3 or self.run.ranked.avgdl is not None))
        self.page.setEnabled(bool(self.run.ranked.count))
        self.previous_page.setEnabled(self.page.value() > 1)
        self.next_page.setEnabled(self.page.value() < self.page.maximum())
        renderers = (
            lambda: transformation(self.run),
            lambda: set_steps(self.run, self.part.currentIndex()),
            lambda: candidate_page(self.run, self.page.value()),
            lambda: ranking_details(self.run, self.scored_document.currentIndex()),
        )
        self.reader.setHtml(renderers[step]())
