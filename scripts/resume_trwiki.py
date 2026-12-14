"""Wikimedia dökümünü bayt aralıklarıyla, kesildiğinde kaldığı yerden indirir."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
from time import sleep
from urllib.parse import urlsplit


CHUNK_BYTES = 16 * 1024 * 1024
USER_AGENT = "arama21/0.1 (Turkish Wikipedia inverted-index coursework)"


@dataclass(frozen=True)
class Chunk:
    path: Path
    first: int
    last: int

    @property
    def size(self):
        return self.last - self.first + 1


def existing_bytes(path):
    return path.stat().st_size if path.exists() else 0


def recover_pending(chunk, total):
    incoming = chunk.path.with_name(chunk.path.name + ".incoming")
    headers = incoming.with_name(incoming.name + ".headers")
    current = existing_bytes(chunk.path)
    if incoming.exists() and headers.exists():
        header = f"content-range: bytes {chunk.first + current}-{chunk.last}/{total}"
        size = incoming.stat().st_size
        if 0 < size <= chunk.size - current and header in headers.read_text(encoding="latin1").lower().splitlines():
            with incoming.open("rb") as source, chunk.path.open("ab") as destination:
                shutil.copyfileobj(source, destination)
            current += size
        incoming.unlink()
        headers.unlink()
    return current


def fetch(chunk, total, urls):
    for attempt in range(10):
        current = recover_pending(chunk, total)
        if current == chunk.size:
            return
        if current > chunk.size:
            raise ValueError(f"Çalışma parçası beklenenden büyük. {chunk.path}")
        first = chunk.first + current
        incoming = chunk.path.with_name(chunk.path.name + ".incoming")
        headers = incoming.with_name(incoming.name + ".headers")
        url = urls[attempt % len(urls)]
        ran = subprocess.run([
            "curl.exe", "--fail", "--silent", "--show-error", "--location",
            "--connect-timeout", "20", "--speed-time", "30", "--speed-limit", "16384",
            "--max-time", "90", "--max-filesize", str(chunk.size - current),
            "--user-agent", USER_AGENT, "--range", f"{first}-{chunk.last}",
            "--dump-header", str(headers), "--output", str(incoming), f"{url}?range={first}-{chunk.last}",
        ], check=False, capture_output=True)
        received = recover_pending(chunk, total)
        print(f"{chunk.first}-{chunk.last} · {received}/{chunk.size} bayt · {urlsplit(url).netloc} · curl {ran.returncode}", flush=True)
        if received == chunk.size:
            return
        if received == current:
            sleep(min(10, 2 + attempt))
    raise OSError(f"İndirme parçası tamamlanamadı. {chunk.path.name}")


def download(url, raw, total, destination):
    third = (total + 2) // 3
    prefix = Path(str(raw) + ".part")
    ranges = []
    start = max(third, existing_bytes(prefix))
    ranges.append(Chunk(prefix, 0, start - 1))
    while start < total:
        end = min(total - 1, start + third - 1)
        ranges.append(Chunk(Path(f"{raw}.range-{len(ranges)}"), start, end))
        start = end + 1

    ordered = []
    pieces = []
    for region in ranges:
        current = recover_pending(region, total)
        if current > region.size:
            raise ValueError(f"Çalışma bölümü beklenenden büyük. {region.path}")
        if current:
            ordered.append((region.path, current))
        for first in range(region.first + current, region.last + 1, CHUNK_BYTES):
            piece = Chunk(Path(f"{raw}.chunk-{first}"), first, min(region.last, first + CHUNK_BYTES - 1))
            pieces.append(piece)
            ordered.append((piece.path, piece.size))

    original = urlsplit(url).path
    mirror = "https://ftp.acc.umu.se/mirror/wikimedia.org" + original
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda chunk: fetch(chunk, total, (url, mirror)), pieces))
    with destination.open("wb") as output:
        for path, size in ordered:
            with path.open("rb") as data:
                if existing_bytes(path) != size:
                    raise OSError(f"Beklenmeyen parça boyutu. {path.name}")
                shutil.copyfileobj(data, output)
        if output.tell() != total:
            raise OSError("Birleştirilen dökümün boyutu beklenenden farklı.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("url")
    cli.add_argument("raw", type=Path)
    cli.add_argument("total", type=int)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    if args.total < 3:
        cli.error("Döküm boyutu geçersiz.")
    download(args.url, args.raw, args.total, args.destination)


if __name__ == "__main__":
    main()
