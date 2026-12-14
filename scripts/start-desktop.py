"""Install the source demo in a virtual environment and open the desktop app."""

import argparse
import bz2
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv


ROOT = Path(__file__).resolve().parents[1]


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


def main():
    parser = argparse.ArgumentParser(description="Arama 2.1 masaüstü uygulamasını kaynaktan aç.")
    parser.add_argument("--index", type=Path, help="Örnek veri yerine hazır Vikipedi dizinini aç")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 veya üstü gerekiyor.")
    if args.index is not None and not (args.index / "collection.json").is_file():
        parser.error(f"Dizin manifesti bulunamadı: {args.index / 'collection.json'}")

    try:
        python = prepare_python()
        index = args.index.resolve() if args.index is not None else prepare_demo(python)
        print("Arama 2.1 açılıyor…", flush=True)
        return subprocess.run(
            [str(python), "-X", "utf8", "-m", "arama21.desktop", "--index", str(index), "--no-images"],
            cwd=ROOT,
        ).returncode
    except (OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Masaüstü demosu hazırlanamadı. {error}\n")


if __name__ == "__main__":
    sys.exit(main())
