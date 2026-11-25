"""Edit the constants below, then use VS Code's Run Python File button.

Each run processes one bounded sample, prints/saves statistics, and exits.
Extracted text is not saved unless SAVE_TEXT is enabled.
"""

import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import os
import html
import json
import random
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Literal, NotRequired, TypedDict

import pytesseract
from PIL import Image, ImageFilter, ImageOps

from src.paths import DATA_DIR, IMAGE_DIR, PROJECT_ROOT


TEXT_DIR: Path = DATA_DIR / "image_text"
# Settings for VS Code's Run button; no command-line arguments are needed.
BATCH_SIZE: int = 1000
RANDOM_SAMPLE: bool = True  # Sample across categories instead of only the first folder.
SAMPLE_SEED: int = 42  # Repeatable selection for comparisons.
OCR_WORKERS: int = 4
PROGRESS_EVERY: int = 50
STATISTICS_FILE: Path = DATA_DIR / "ocr_statistics.json"
GALLERY_FILE: Path = DATA_DIR / "ocr_gallery.html"
LANGUAGE: str = "spa"  # Use "spa+eng" for Spanish and English.
PREPROCESS_IMAGES: bool = True  # Retry empty OCR with enhanced images.
UPSCALE_FACTOR: int = 2
MAX_FILTER_DIMENSION: int = 3000  # Bound memory used by the filtered copy.
BLACK_WHITE_THRESHOLD: int = 160  # Pixels below this become black (0-255).
MIN_FILTER_CONFIDENCE: int = 70  # Reject uncertain words from enhanced passes.
MIN_FILTER_WORDS: int = 2  # Require at least two words with 3+ letters/digits.
SAVE_TEXT: bool = False  # Only counts/status are printed unless enabled.
TESSERACT_CMD: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSDATA_DIR: Path = Path.home() / "AppData" / "Local" / "Tesseract-OCR" / "tessdata"
IMAGE_SUFFIXES: set[str] = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}


type OCRStage = Literal["original", "enhanced", "black_white", "none", "failed"]


class OCRData(TypedDict):
    text: list[str]
    conf: list[float | str]


class ImageResult(TypedDict):
    image: str
    stage: OCRStage
    error: str


class BatchStatistics(TypedDict):
    images_processed: int
    preprocessing_enabled: bool
    language: str
    random_sample: bool
    sample_seed: int | None
    counts: dict[OCRStage, int]
    text_detected: int
    detection_percentage: float
    original_detection_percentage: float
    additional_detections_from_preprocessing: int
    detection_percentage_excluding_failures: float | None
    elapsed_seconds: float
    text_saved: bool
    image_results: list[ImageResult]
    note: str
    available_images: NotRequired[int]


def preprocess_image(image: Image.Image) -> Image.Image:
    """Enhance a copy for OCR without changing the source image on disk."""
    grayscale = ImageOps.autocontrast(ImageOps.grayscale(image))
    scale = min(UPSCALE_FACTOR, MAX_FILTER_DIMENSION / max(grayscale.size))
    width, height = grayscale.size
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    if size != grayscale.size:
        grayscale = grayscale.resize(size, Image.Resampling.LANCZOS)
    return grayscale.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=3))


def filtered_text(image: Image.Image, language: str) -> str:
    data: OCRData = pytesseract.image_to_data(
        image, lang=language, config="--psm 11",
        output_type=pytesseract.Output.DICT, timeout=60,
    )
    words = [
        word.strip() for word, confidence in zip(data["text"], data["conf"])
        if float(confidence) >= MIN_FILTER_CONFIDENCE
        and sum(character.isalnum() for character in word) >= 3
    ]
    return " ".join(words) if len(words) >= MIN_FILTER_WORDS else ""


def extract_text_result(image_path: Path, executable: str, language: str) -> tuple[str, OCRStage]:
    """Return OCR text and the pass that detected it (or 'none')."""
    # Normalize formats and orientation; animated/multipage files use frame one.
    pytesseract.pytesseract.tesseract_cmd = executable
    os.environ["TESSDATA_PREFIX"] = str(TESSDATA_DIR)
    with Image.open(image_path) as image:
        normalized = ImageOps.exif_transpose(image).convert("RGB")
        text = pytesseract.image_to_string(
            normalized,
            lang=language,
            timeout=60,
        )
        if text.strip() or not PREPROCESS_IMAGES:
            return text, "original" if text.strip() else "none"

        enhanced = preprocess_image(normalized)
        # Sparse-text mode helps find disconnected captions and poster lettering.
        text = filtered_text(enhanced, language)
        if text.strip():
            return text, "enhanced"
        black_white = enhanced.point(lambda pixel: 255 if pixel >= BLACK_WHITE_THRESHOLD else 0)
        text = filtered_text(black_white, language)
        return text, "black_white" if text.strip() else "none"


def extract_text(image_path: Path, executable: str, language: str) -> str:
    return extract_text_result(image_path, executable, language)[0]


def analyze_image(path: Path, executable: str) -> OCRStage:
    text, stage = extract_text_result(path, executable, LANGUAGE)
    if SAVE_TEXT:
        relative = path.relative_to(IMAGE_DIR)
        output = TEXT_DIR / relative.parent / (relative.name + ".txt")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    return stage


def run_batch(paths: list[Path], executable: str) -> BatchStatistics:
    """Process one batch and return statistics, without retaining OCR text."""
    started = time.perf_counter()
    counts: dict[OCRStage, int] = dict.fromkeys(("original", "enhanced", "black_white", "none", "failed"), 0)
    image_results: list[ImageResult] = []
    # Avoid multiplying Tesseract's internal threads by the number of workers.
    os.environ["OMP_THREAD_LIMIT"] = "1"
    with ThreadPoolExecutor(max_workers=OCR_WORKERS) as pool:
        pending = {pool.submit(analyze_image, path, executable): path for path in paths}
        for completed, future in enumerate(as_completed(pending), 1):
            relative = pending[future].relative_to(IMAGE_DIR).as_posix()
            message = ""
            try:
                stage = future.result()
            except (OSError, ValueError, RuntimeError, pytesseract.TesseractError) as error:
                stage = "failed"
                message = str(error)
                print(f"Failed {pending[future].relative_to(IMAGE_DIR)}: {error}", flush=True)
            counts[stage] += 1
            image_results.append({"image": relative, "stage": stage, "error": message})
            if completed % PROGRESS_EVERY == 0 or completed == len(paths):
                detected = counts["original"] + counts["enhanced"] + counts["black_white"]
                print(f"Processed {completed}/{len(paths)}; text detected: {detected} ({detected / completed:.2%})", flush=True)

    detected = counts["original"] + counts["enhanced"] + counts["black_white"]
    total = len(paths)
    successful = total - counts["failed"]
    return {
        "images_processed": total,
        "preprocessing_enabled": PREPROCESS_IMAGES,
        "language": LANGUAGE,
        "random_sample": RANDOM_SAMPLE,
        "sample_seed": SAMPLE_SEED if RANDOM_SAMPLE else None,
        "counts": counts,
        "text_detected": detected,
        "detection_percentage": round(100 * detected / total, 2) if total else 0,
        "original_detection_percentage": round(100 * counts["original"] / total, 2) if total else 0,
        "additional_detections_from_preprocessing": counts["enhanced"] + counts["black_white"],
        "detection_percentage_excluding_failures": round(100 * detected / successful, 2) if successful else None,
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "text_saved": SAVE_TEXT,
        "image_results": sorted(image_results, key=lambda result: result["image"]),
        "note": "OCR output is not ground truth; false positives and missed text have not been manually verified.",
    }


def write_gallery(statistics: BatchStatistics, output: Path) -> None:
    """Save original-image previews and detection metadata, never OCR text."""
    labels: dict[OCRStage, str] = {
        "original": "Text detected · original image",
        "enhanced": "Text detected · enhanced image",
        "black_white": "Text detected · black-and-white filter",
        "none": "No text detected",
        "failed": "Processing error",
    }
    cards: list[str] = []
    for index, result in enumerate(statistics["image_results"], 1):
        name = html.escape(result["image"])
        uri = html.escape((IMAGE_DIR / result["image"]).resolve().as_uri(), quote=True)
        stage = result["stage"]
        detail = ""
        if stage == "none":
            detail = "All preprocessing passes tried." if statistics["preprocessing_enabled"] else "Preprocessing disabled."
        elif stage == "original":
            detail = "Preprocessing not needed."
        elif stage == "failed":
            detail = result["error"]
        cards.append(
            f'<article data-stage="{stage}"><h2>{index}. {name}</h2>'
            f'<p class="status {stage}">{labels[stage]}</p><p>{html.escape(detail)}</p>'
            f'<a href="{uri}" target="_blank" rel="noopener"><img loading="lazy" src="{uri}" alt="{name}"></a></article>'
        )
    total = statistics["images_processed"]
    counts = statistics["counts"]
    rows = "".join(
        f'<tr><td>{label}</td><td>{count}</td><td>{100 * count / total if total else 0:.2f}%</td></tr>'
        for label, count in [
            ("Text detected (all passes)", statistics["text_detected"]),
            ("Original image", counts["original"]),
            ("Additional detections: enhanced", counts["enhanced"]),
            ("Additional detections: black-and-white", counts["black_white"]),
            ("No text detected", counts["none"]), ("Processing errors", counts["failed"]),
        ]
    )
    page = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>OCR batch report</title>
<style>body{font:16px system-ui;margin:24px;background:#f0f2f5;color:#172133}header,nav{background:white;padding:20px;border-radius:12px;margin-bottom:20px}h1{margin-top:0}table{border-collapse:collapse}td,th{padding:7px 20px 7px 0;text-align:left;border-bottom:1px solid #ddd}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(350px,100%),1fr));gap:20px}article{padding:16px;background:white;border-radius:12px}article[hidden]{display:none}h2{font-size:15px;overflow-wrap:anywhere}article p{overflow-wrap:anywhere;font-size:14px}img{width:100%;height:320px;object-fit:contain}select,input{font:inherit;padding:8px;max-width:100%;margin:4px}.status{font-weight:700}.original{color:#176443}.enhanced,.black_white{color:#234bba}.failed{color:#a12020}</style><header>'''
    page += f'<h1>OCR batch report · {total:,} images</h1><p><strong>{statistics["detection_percentage"]:.2f}% returned text</strong> · Preprocessing: {"enabled" if statistics["preprocessing_enabled"] else "disabled"} · Language: {html.escape(statistics["language"])} · Random sample seed: {statistics["sample_seed"]}</p>'
    page += f'<table><thead><tr><th>Result</th><th>Images</th><th>Of batch</th></tr></thead><tbody>{rows}</tbody></table>'
    page += '<p>Processing errors mean unreadable images or OCR failures. False positives and missed text have not been manually verified. Previews show the original images; filters run only in memory.</p>'
    page += f'<p>Extracted text saved: {"yes" if statistics["text_saved"] else "no"}. Click any preview to open the original.</p></header>'
    page += '''<nav><label>Show <select id="filter"><option value="all">All images</option><option value="detected">Any text detected</option><option value="original">Detected without preprocessing</option><option value="preprocessed">Additional detections from preprocessing</option><option value="enhanced">Enhanced detections</option><option value="black_white">Black-and-white detections</option><option value="none">No text detected</option><option value="failed">Processing errors</option></select></label><label> Search filename <input id="search" type="search"></label> <span id="visible"></span></nav><main>'''
    page += "".join(cards)
    page += '''</main><script>const cards=[...document.querySelectorAll('article')],filter=document.querySelector('#filter'),search=document.querySelector('#search');function update(){let visible=0;for(const card of cards){const stage=card.dataset.stage,value=filter.value;const match=value==='all'||stage===value||(value==='detected'&&['original','enhanced','black_white'].includes(stage))||(value==='preprocessed'&&['enhanced','black_white'].includes(stage));card.hidden=!(match&&card.querySelector('h2').textContent.toLowerCase().includes(search.value.toLowerCase()));if(!card.hidden)visible++;}document.querySelector('#visible').textContent=visible+' images shown';}filter.addEventListener('change',update);search.addEventListener('input',update);update();</script></html>'''
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")


def main() -> int:
    if not isinstance(BATCH_SIZE, int) or isinstance(BATCH_SIZE, bool) or BATCH_SIZE <= 0:
        print("BATCH_SIZE must be a positive integer.")
        return 1
    if not IMAGE_DIR.is_dir():
        print(f"Image directory does not exist: {IMAGE_DIR}")
        return 1
    executable = shutil.which(TESSERACT_CMD)
    if executable is None:
        print("Tesseract was not found. Set TESSERACT_CMD to the executable's full path.")
        return 1

    candidates = sorted(path for path in IMAGE_DIR.rglob("*")
                        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)
    # Select exactly one bounded batch; random sampling covers the whole archive.
    paths = (sorted(random.Random(SAMPLE_SEED).sample(candidates, min(BATCH_SIZE, len(candidates))))
             if RANDOM_SAMPLE else candidates[:BATCH_SIZE])
    if not paths:
        print("No supported images found.")
        return 0

    print(f"Testing {len(paths)} of {len(candidates)} images; preprocessing={PREPROCESS_IMAGES}, random sample={RANDOM_SAMPLE}", flush=True)
    statistics = run_batch(paths, executable)
    statistics["available_images"] = len(candidates)
    STATISTICS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATISTICS_FILE.write_text(json.dumps(statistics, indent=2), encoding="utf-8")
    write_gallery(statistics, GALLERY_FILE)
    print(json.dumps({key: value for key, value in statistics.items() if key != "image_results"}, indent=2), flush=True)
    print(f"Statistics saved to {STATISTICS_FILE}")
    print(f"Gallery saved to {GALLERY_FILE}")
    return 1 if statistics["counts"]["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
