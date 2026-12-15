"""Set up the source checkout and open the desktop app."""

import argparse
import bz2
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
import venv
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
INDEX_RELEASE = "v2.1.0"
INDEX_URL = (
    "https://github.com/eyyupahmet24-arch/proje-2-1/releases/download/"
    f"{INDEX_RELEASE}/Arama21-Turkce-Vikipedi-Dizini.zip"
)
INDEX_BYTES = 878_448_327
INDEX_SHA256 = "b39620f2ed22044dcb56259184d540b6f114e7de281a7a8d8350d6015b66cab9"
INDEX_DOCUMENTS = 709_174
INDEX_SHARDS = 89
DOWNLOAD_CHUNK = 32 * 1024 * 1024
DOWNLOAD_WORKERS = 4


def prepare_python():
    environment = ROOT / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    installed = environment / ".arama21-desktop"
    fingerprint = hashlib.sha256((ROOT / "pyproject.toml").read_bytes()).hexdigest()
    if not python.is_file():
        installed.unlink(missing_ok=True)
        print("Python sanal ortamı kuruluyor…", flush=True)
        venv.create(environment, with_pip=True)
    if not installed.is_file() or installed.read_text() != fingerprint:
        print("Arama 2.1 bağımlılıkları kuruluyor…", flush=True)
        subprocess.run(
            [str(python), "-m", "pip", "install", "-e", ".[wiki,desktop]"], cwd=ROOT, check=True,
        )
        installed.write_text(fingerprint)
    return python


def prepare_demo(python):
    source = (ROOT / "examples/demo-wiki.xml").read_bytes()
    cache = ROOT / ".local/desktop-demo"
    index = cache / hashlib.sha256(source).hexdigest()[:16]
    if (index / "collection.json").is_file():
        return index

    cache.mkdir(parents=True, exist_ok=True)
    print("Üç örnek makalenin arama dizini hazırlanıyor…", flush=True)
    with TemporaryDirectory(dir=cache) as work:
        archive = Path(work) / "demo-wiki.xml.bz2"
        archive.write_bytes(bz2.compress(source))
        staged = Path(work) / "index"
        wiki = [str(python), "-X", "utf8", "-m", "arama21.wiki"]
        subprocess.run(
            [*wiki, "build", str(archive), str(staged), "--limit", "3", "--batch-size", "2", "--workers", "1"],
            cwd=ROOT, check=True,
        )
        subprocess.run([*wiki, "build-skips", str(staged)], cwd=ROOT, check=True)
        try:
            staged.rename(index)
        except OSError:
            if not (index / "collection.json").is_file():
                raise
    return index


def read_index_range(start):
    end = min(start + DOWNLOAD_CHUNK, INDEX_BYTES) - 1
    length = end - start + 1
    request = Request(INDEX_URL, headers={"Range": f"bytes={start}-{end}"})
    expected = f"bytes {start}-{end}/{INDEX_BYTES}"
    for attempt in range(3):
        try:
            with urlopen(request, timeout=45) as response:
                if response.status != 206 or response.headers.get("Content-Range") != expected:
                    raise OSError("GitHub istenen dosya aralığını döndürmedi.")
                chunk = response.read(length + 1)
                if len(chunk) != length:
                    raise OSError("GitHub’dan gelen dosya parçası eksik.")
                return chunk
        except (OSError, HTTPException) as error:
            if attempt == 2:
                raise OSError(f"GitHub’dan veri indirilemedi. {error}") from error


def download_index(archive):
    print("Tam Türkçe Vikipedi dizini GitHub’dan indiriliyor (yaklaşık 880 MB)…", flush=True)
    digest = hashlib.sha256()
    downloaded = 0
    last_progress = 0
    batch_size = DOWNLOAD_CHUNK * DOWNLOAD_WORKERS
    with archive.open("wb") as output, ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
        for start in range(0, INDEX_BYTES, batch_size):
            offsets = range(start, min(start + batch_size, INDEX_BYTES), DOWNLOAD_CHUNK)
            for chunk in pool.map(read_index_range, offsets):
                digest.update(chunk)
                output.write(chunk)
                downloaded += len(chunk)
                progress = downloaded * 10 // INDEX_BYTES
                if progress > last_progress:
                    print(f"İndirme %{progress * 10}", flush=True)
                    last_progress = progress
    if digest.hexdigest() != INDEX_SHA256:
        raise ValueError("İndirilen dizin arşivi SHA-256 doğrulamasını geçemedi.")


def prepare_full_index():
    cache = ROOT / ".local/desktop-full"
    destination = cache / f"{INDEX_RELEASE}-{INDEX_SHA256[:12]}"
    index = destination / "full-index"
    if (index / "collection.json").is_file():
        return index

    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as work:
        archive = Path(work) / "index.zip"
        download_index(archive)
        print("Doğrulanan arşiv açılıyor…", flush=True)
        staged = Path(work) / "ready"
        with ZipFile(archive) as bundle:
            bundle.extractall(staged)
        manifest = json.loads((staged / "full-index/collection.json").read_bytes())
        if (manifest.get("format") != "arama21-segments"
                or manifest.get("counts", {}).get("main_articles") != INDEX_DOCUMENTS
                or len(manifest.get("shards", [])) != INDEX_SHARDS):
            raise ValueError("Arşivde beklenen tam Türkçe Vikipedi dizini bulunamadı.")
        try:
            staged.rename(destination)
        except OSError:
            if not (index / "collection.json").is_file():
                raise
    return index


def main():
    parser = argparse.ArgumentParser(description="Arama 2.1 masaüstü uygulamasını kaynaktan aç.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Depodaki üç örnek makaleyi aç")
    mode.add_argument("--index", type=Path, help="Belirtilen hazır Vikipedi dizinini aç")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 veya üstü gerekiyor.")
    if args.index is not None and not (args.index / "collection.json").is_file():
        parser.error(f"Dizin manifesti bulunamadı: {args.index / 'collection.json'}")

    try:
        python = prepare_python()
        if args.index is not None:
            index = args.index.resolve()
        elif args.demo:
            index = prepare_demo(python)
        else:
            index = prepare_full_index()
        command = [str(python), "-X", "utf8", "-m", "arama21.desktop", "--index", str(index)]
        if args.demo:
            command.append("--no-images")
        print("Arama 2.1 açılıyor…", flush=True)
        return subprocess.run(command, cwd=ROOT).returncode
    except (OSError, HTTPException, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Arama 2.1 açılamadı. {error}\n")
    except KeyboardInterrupt:
        parser.exit(130, "Arama 2.1 işlemi iptal edildi.\n")


if __name__ == "__main__":
    sys.exit(main())
