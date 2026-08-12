import json
from concurrent.futures import ThreadPoolExecutor
from itertools import repeat
from pathlib import Path


def get_ocr_fulltext_one(filepath: str | Path) -> str:
    with Path(filepath).open(encoding="utf-8") as handle:
        data = json.load(handle)

    return data["fullTextAnnotation"]["text"]


def extract_ocr_fulltext(src_dir: str, dst_dir: str, max_workers: int = 4) -> None:
    if max_workers < 1:
        raise ValueError("max_workers must be at least one")
    destination_dir = Path(dst_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)

    files = tuple(sorted(Path(src_dir).glob("*.json")))
    if max_workers < 2:
        for file in files:
            _extract_ocr_fulltext_one(file, destination_dir)
        return

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for _ in executor.map(_extract_ocr_fulltext_one, files, repeat(destination_dir)):
            continue


def _extract_ocr_fulltext_one(src: Path, destination_dir: Path) -> None:
    text = get_ocr_fulltext_one(src)
    dst = destination_dir / f"{src.stem}.txt"
    dst.write_text(text, encoding="utf-8")
