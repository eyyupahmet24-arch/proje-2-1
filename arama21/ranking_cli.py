"""Sıralı aramanın komut satırı seçenekleri ve sonuç satırları."""

from dataclasses import asdict

from .ranking import B, K1, RankedHit, rank


def add_ranking_options(parser):
    parser.add_argument(
        "--rank", choices=("boolean", "text"), help="Boole adaylarını veya düz metin birleşimini BM25 ile sırala",
    )
    parser.add_argument("--explain", action="store_true", help="BM25 terim katkılarını göster")


def wiki_source_url(document):
    if document.source_revision_id is not None:
        return f"https://tr.wikipedia.org/w/index.php?oldid={document.source_revision_id}"
    if document.source_page_id is not None:
        return f"https://tr.wikipedia.org/wiki/Special:Redirect/page/{document.source_page_id}"
    return None


def hit_row(index, hit: RankedHit, *, wiki=False):
    document = index.document(hit.doc_id)
    preview = " ".join(document.text.split())
    if len(preview) > 220:
        preview = preview[:219].rstrip() + "…"
    row = {"doc_id": hit.doc_id, "title": document.title, "snippet": preview, "score": hit.score}
    if wiki:
        url = wiki_source_url(document)
        if url is not None:
            row["source_url"] = url
        if document.source_revision_id is not None:
            row["source_revision_id"] = document.source_revision_id
    if hit.explanation is not None:
        row["explanation"] = asdict(hit.explanation)
    return row


def ranked_results(index, args, *, wiki=False, stats=None):
    result = rank(index, args.query, mode=args.rank, limit=args.show, explain=args.explain, stats=stats)
    output = {
        "count": result.count,
        "shown": len(result.hits),
        "ranking": result.ranking,
        "candidate_ms": result.candidate_ms,
        "ranking_ms": result.ranking_ms,
        "results": [hit_row(index, hit, wiki=wiki) for hit in result.hits],
    }
    if args.explain and result.avgdl is not None:
        output["bm25"] = {"N": index.doc_count, "avgdl": result.avgdl, "k1": K1, "b": B}
    return output
