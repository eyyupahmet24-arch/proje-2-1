"""Yerel Boole motoru için etkileşimli Windows terminali."""

from json import JSONDecodeError
from time import perf_counter
from urllib.error import URLError

from .intent import compile_rules
from .intent_model import (
    BOOLEAN_PROMPT, GUARDED_BOOLEAN_PROMPT, RETRY_BOOLEAN_PROMPT, compile_grounded_model_response,
    compile_model_response, compile_short_explicit_query, model_plan, request_plan, verify_model_topics,
)
from .query import And, QuerySyntaxError, Term
from .ranking import rank
from .ranking_cli import hit_row
from .text import WORDS


RANKED_COMMANDS = {":bm25": "boolean", ":metin": "text"}


def run_query(index, query):
    if {"AND", "OR", "NOT"}.intersection(WORDS.findall(query)):
        return "Yazılan Boole sorgusu", query, index.search(query)

    terms = tuple(dict.fromkeys(index.analyzer.analyze(query)))
    if not terms:
        raise QuerySyntaxError("Aranabilir bir sözcük bulunamadı.")
    nodes = tuple(Term(term) for term in terms)
    expression = nodes[0] if len(nodes) == 1 else And(nodes)
    return "Düz metin (işlenmiş sözcükler)", " AND ".join(terms), index.evaluate(expression)


def _request_boolean_plan(text, analyzer, port, *, guarded, python_assist):
    prompts = (GUARDED_BOOLEAN_PROMPT, RETRY_BOOLEAN_PROMPT) if guarded else (BOOLEAN_PROMPT,)
    for attempt, prompt in enumerate(prompts, 1):
        content, _, finish = request_plan(text, port=port, prompt=prompt, max_tokens=80, boolean=True)
        try:
            if guarded:
                plan, repair = compile_grounded_model_response(content, text, analyzer, finish=finish)
            else:
                plan, repair = compile_model_response(content, text, analyzer, finish=finish, python_assist=python_assist)
        except (QuerySyntaxError, JSONDecodeError):
            if attempt == len(prompts):
                if guarded:
                    plan = compile_short_explicit_query(text, analyzer)
                    if plan is not None:
                        return plan, "açık-kısa-sorgu", False
                raise
        else:
            return plan, repair, attempt > 1


def run_console(index, *, model_port=None, model_first=False, turkish_sft=False, python_assist=False):
    count = f"{index.doc_count:,}".replace(",", ".")
    guarded_model = model_first and not turkish_sft
    model_label = "Qwen3.5-4B"
    if turkish_sft:
        support = "Python destekli" if python_assist else "Python desteksiz"
        model_label = f"Qwen3.5-4B Turkish SFT ({support})"
    print(f"Arama hazır. Koleksiyon {count} makale.")
    if model_first:
        print("Türkçe cümleni doğrudan yaz. Büyük harfli AND, OR, NOT içeren sorgular doğrudan dizine gider.")
    else:
        print("Düz metin sözcükleri AND ile aranır. Boole yazmak için büyük harfle AND, OR, NOT kullan.")
    print("Sıralı arama için :bm25 Boole sorgusu veya :metin arama sözcükleri yaz.")
    print("Türkçe yorumlama için :yorumla ve ardından cümleni yaz. Çıkmak için :çıkış yaz.")
    if model_port is not None:
        print("Yerel model ile denemek için :model ve ardından cümleni yaz.")
    if turkish_sft:
        print(f"Etkin model: {model_label}")
    while True:
        try:
            query = input("\nSorgu> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if query.casefold() in {":çıkış", ":exit"}:
            return
        if not query:
            continue
        started = perf_counter()
        conditions = ()
        model_ms = None
        try:
            command, _, sentence = query.partition(" ")
            command = command.casefold()
            if command in RANKED_COMMANDS:
                try:
                    _show_ranked(index, sentence, RANKED_COMMANDS[command])
                except (OSError, ValueError) as exc:
                    print(f"Arama tamamlanamadı. {exc}")
                continue
            boolean_model_command = (turkish_sft or guarded_model) and command == ":model"
            if command in {":yorumla", ":model"} and not boolean_model_command:
                plan, mode = _interpret(command, sentence, index.analyzer, model_port)
                expression = plan.query
                conditions = plan.conditions + plan.notes
                ids = index.search(expression)
            elif boolean_model_command or (model_first and not {"AND", "OR", "NOT"}.intersection(WORDS.findall(query))):
                search_text = sentence.strip() if boolean_model_command else query
                if not search_text:
                    raise QuerySyntaxError("Komutun ardından aranacak cümleyi yaz.")
                try:
                    plan, repair, retried = _request_boolean_plan(
                        search_text, index.analyzer, model_port, guarded=guarded_model,
                        python_assist=python_assist,
                    )
                except (QuerySyntaxError, URLError, TimeoutError, JSONDecodeError, KeyError, IndexError) as exc:
                    raise QuerySyntaxError(f"Model planı çalıştırılamadı. {exc}") from exc
                else:
                    if repair == "açık-kısa-sorgu":
                        mode = "Cümlenin açık terimleriyle oluşturulan Boole"
                        print("Model planı doğrulanamadı. Kısa arama isteği doğrudan işlendi.")
                    else:
                        mode = f"{model_label} ile oluşturulan Boole"
                        if retried:
                            print("İlk plan doğrulanamadı. İkinci model planı kullanıldı.")
                        if repair:
                            print(f"Python doğrulamasıyla düzeltildi: {repair.replace('-', ' ')}.")
                model_ms = (perf_counter() - started) * 1000
                started = perf_counter()
                expression = plan.query
                conditions = plan.conditions + plan.notes
                ids = index.search(expression)
            else:
                mode, expression, ids = run_query(index, query)
        except QuerySyntaxError as exc:
            print(f"Sorgu hatası. {exc}")
            continue
        elapsed_ms = (perf_counter() - started) * 1000
        hits = f"{len(ids):,}".replace(",", ".")
        print(f"{mode} → {expression}")
        if guarded_model and any(condition.startswith("Uygulanmayan koşul") for condition in conditions):
            print("Kısmi sonuçlar. Aşağıdaki konu veya tür koşulları adaylara uygulanmadı.")
        for condition in conditions:
            print(condition)
        print(f"Bulunan belge sayısı = {hits} / {count}")
        if model_ms is not None:
            print(f"Qwen dönüşüm süresi = {model_ms:.2f} ms")
        print(f"Aday bulma süresi = {elapsed_ms:.2f} ms")


def _show_ranked(index, query, mode):
    if not query.strip():
        raise QuerySyntaxError("Komutun ardından sorgunu yaz.")
    result = rank(index, query, mode=mode, limit=10, explain=True)
    label = "BM25" if result.ranking == "bm25" else "Boole"
    print(f"{label} · {result.count} aday · {len(result.hits)} sonuç gösteriliyor")
    print(f"Aday bulma = {result.candidate_ms:.2f} ms · Sıralama = {result.ranking_ms:.2f} ms")
    if result.avgdl is not None:
        print(f"Koleksiyon ortalama belge uzunluğu = {result.avgdl:.2f} token")
    for position, hit in enumerate(result.hits, 1):
        row = hit_row(index, hit, wiki=True)
        score = f" · Puan {hit.score:.4f}" if hit.score is not None else ""
        print(f"{position}. {row['title']} · DocID {hit.doc_id}{score}")
        if row["snippet"]:
            print(f"   {row['snippet']}")
        if "source_url" in row:
            print(f"   {row['source_url']}")
        if hit.explanation is not None:
            detail = hit.explanation
            print(f"   Uzunluk {detail.document_length} · Uzunluk düzeltmesi {detail.length_norm:.4f}")
            for term in detail.terms:
                print(f"   {term.term} · TF {term.tf} · df {term.df} · IDF {term.idf:.4f} · Katkı {term.score:.4f}")


def _interpret(command, sentence, analyzer, model_port):
    rule_label = "Türkçe kurallarla oluşturulan Boole"
    if not sentence.strip():
        raise QuerySyntaxError("Komutun ardından aranacak cümleyi yaz.")
    if command == ":yorumla":
        return compile_rules(sentence, analyzer), rule_label
    if model_port is None:
        raise QuerySyntaxError("Model için oturumu -ModelPort seçeneğiyle aç.")
    try:
        plan = model_plan(sentence, analyzer, port=model_port)
        verify_model_topics(plan, sentence, analyzer)
        return plan, "Yerel modelle oluşturulan Boole"
    except (QuerySyntaxError, URLError, TimeoutError, JSONDecodeError, KeyError, IndexError) as exc:
        print(f"Model planı reddedildi veya alınamadı. {exc}")
        return compile_rules(sentence, analyzer), rule_label
