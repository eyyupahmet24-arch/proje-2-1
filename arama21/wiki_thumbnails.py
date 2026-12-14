"""Vikipedi kartları için isteğe bağlı küçük görseller."""

from functools import lru_cache
from io import BytesIO
import json
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from PIL import Image


USER_AGENT = "Arama21/0.1 (local Turkish Wikipedia search demo)"
IMAGE_SIZE = (128, 100)


def _read(url):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=4) as response:
        return response.read(1024 * 1024)


def thumbnail_links(page_ids):
    if not page_ids:
        return {}
    params = urlencode({
        "action": "query", "format": "json", "formatversion": 2,
        "prop": "pageimages", "piprop": "thumbnail|name", "pithumbsize": 160,
        "pilicense": "free", "pageids": "|".join(map(str, page_ids)),
    })
    try:
        pages = json.loads(_read(f"https://tr.wikipedia.org/w/api.php?{params}")).get("query", {}).get("pages", [])
    except (OSError, ValueError):
        return {}
    links = {}
    for page in pages:
        url = page.get("thumbnail", {}).get("source", "")
        parsed = urlsplit(url)
        if (page.get("pageimage") and parsed.scheme == "https"
                and parsed.hostname in {"thumb.wikimedia.org", "upload.wikimedia.org"}):
            filename = quote(page["pageimage"].replace(" ", "_"), safe="")
            links[page["pageid"]] = url, f"https://tr.wikipedia.org/wiki/Dosya:{filename}"
    return links


@lru_cache(maxsize=128)
def load_thumbnail(url):
    with Image.open(BytesIO(_read(url))) as original:
        original.thumbnail(IMAGE_SIZE, Image.Resampling.LANCZOS)
        return original.convert("RGBA")
