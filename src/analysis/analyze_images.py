import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import asyncio
import argparse
import hashlib
import io
import os
import re
from collections import defaultdict
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NotRequired, TypedDict
from urllib.parse import unquote, urljoin, urlparse

import aiohttp
from bs4 import BeautifulSoup, Tag
from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from PIL import Image, UnidentifiedImageError

from src.analysis.article_parser import extract_heading_date, format_date
from src.files import atomic_output
from src.paths import EXCEL_DIR, HTML_DIR, IMAGE_DIR


# None means every category / every saved article.
CATEGORIES_TO_ANALYZE: Collection[str] | None = None 
MAX_ARTICLES: int | None = None
CONCURRENT_DOWNLOADS: int = 30
HTML_READ_WORKERS: int = 8
THUMBNAIL_SIZE: tuple[int, int] = (88, 66)
PROGRESS_EVERY: int = 100
IMAGE_EXCEL_DIR: Path = EXCEL_DIR / "images"
ARTICLE_URL_TEMPLATE: str = "https://argentina.indymedia.org/news/{year}/{month}/{article_id}.php"

IMAGE_SUFFIXES: set[str] = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg", ".avif"}
CONTENT_TYPE_SUFFIXES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/tiff": ".tif",
    "image/svg+xml": ".svg",
    "image/avif": ".avif",
}
RETRYABLE_STATUSES: set[int] = {429, 500, 502, 503, 504}
RESERVED_NAMES: set[str] = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


@dataclass
class ImageJob:
    url: str
    category: str
    year: str
    month: str
    stem: str
    suffix: str
    collision: bool = False
    path: Path | None = None
    digest: str = ""
    status: Literal["", "Downloaded", "Reused", "Failed", "Missing (offline)"] = ""
    error: str = ""

    @property
    def base_name(self) -> str:
        name = f"{self.year}_{self.month}_{self.stem}"
        if self.collision:
            name += "_" + hashlib.sha256(self.url.encode("utf-8")).hexdigest()[:10]
        return name

    @property
    def directory(self) -> Path:
        return IMAGE_DIR / self.category


class ImageRecord(TypedDict):
    article_url: str
    posted: datetime | None
    category: str
    description: str
    image_url: str
    year: str
    month: str
    job: NotRequired[ImageJob]


type ImageKey = tuple[str, str, str, str]
type CollisionKey = tuple[str, str, str, str, str]


def sanitize_stem(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    if not value:
        return "image"
    if value.upper() in RESERVED_NAMES:
        value = "_" + value
    if len(value) > 100:
        value = value[:85] + "_" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return value


def image_name_parts(image_url: str) -> tuple[str, str]:
    original = Path(unquote(urlparse(image_url).path)).name
    suffix = Path(original).suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return sanitize_stem(Path(original).stem), suffix
    return sanitize_stem(Path(original).stem if original else "image"), ""


def article_identity(path: Path) -> tuple[str, str, str] | None:
    match = re.fullmatch(r"(\d{4})_(\d{2})_(\d+)", path.stem)
    return (match.group(1), match.group(2), match.group(3)) if match else None


def article_image_records(path: Path) -> list[ImageRecord]:
    identity = article_identity(path)
    if identity is None:
        return []
    
    year, month, article_id = identity
    article_url = ARTICLE_URL_TEMPLATE.format(
        year=year, month=month, article_id=article_id
    )
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "lxml")
    content = soup.find("div", class_="content")
    if not content:
        return []
    heading = content.find("p", class_="heading")
    if not heading:
        return []
    posted = format_date(extract_heading_date(heading))

    records: list[ImageRecord] = []
    seen_urls: set[str] = set()
    for node in heading.next_siblings:
        if not isinstance(node, Tag):
            continue
        classes = set(node.get_attribute_list("class"))
        if node.name == "p" and ({"heading", "addcomment"} & classes):
            break
        for image in node.find_all("img"):
            source = image.get("src") or image.get("data-src")
            if not isinstance(source, str) or not source.strip():
                continue
            image_url = urljoin(article_url, source.strip())
            if urlparse(image_url).scheme not in {"http", "https"}:
                continue
            if image_url in seen_urls:
                continue
            seen_urls.add(image_url)

            description = image.get("alt") or image.get("title") or ""
            if not description:
                figure = image.find_parent("figure")
                caption = figure.find("figcaption") if figure else None
                if caption:
                    description = caption.get_text(" ", strip=True)
            records.append({
                "article_url": article_url,
                "posted": posted,
                "category": path.parent.name,
                "description": str(description).strip()[:1000],
                "image_url": image_url,
                "year": year,
                "month": month,
            })
    return records


def collect_records() -> list[ImageRecord]:
    if not HTML_DIR.exists():
        return []
    categories = sorted(
        folder for folder in HTML_DIR.iterdir()
        if folder.is_dir()
        and (CATEGORIES_TO_ANALYZE is None or folder.name in CATEGORIES_TO_ANALYZE)
    )
    paths = [
        html_path
        for category in categories
        for html_path in sorted(category.glob("*.html"))
    ]
    if MAX_ARTICLES is not None:
        paths = paths[:MAX_ARTICLES]
    records: list[ImageRecord] = []
    print(f"Scanning {len(paths)} saved articles for images...", flush=True)
    with ThreadPoolExecutor(max_workers=HTML_READ_WORKERS) as executor:
        for count, article_records in enumerate(
            executor.map(article_image_records, paths, buffersize=1000), start=1
        ):
            records.extend(article_records)
            if count % 500 == 0:
                print(
                    f"Image scan: {count}/{len(paths)} articles checked; "
                    f"{len(records)} image references found",
                    flush=True,
                )
    print(
        f"Image scan complete: {len(paths)} articles checked; "
        f"{len(records)} image references found",
        flush=True,
    )
    return records


def prepare_jobs(records: list[ImageRecord]) -> list[ImageJob]:
    by_key: dict[ImageKey, ImageJob] = {}
    collisions: defaultdict[CollisionKey, set[str]] = defaultdict(set)
    for record in records:
        stem, suffix = image_name_parts(record["image_url"])
        key = (record["category"], record["year"], record["month"], record["image_url"])
        if key not in by_key:
            by_key[key] = ImageJob(
                url=record["image_url"],
                category=record["category"],
                year=record["year"],
                month=record["month"],
                stem=stem,
                suffix=suffix,
            )
        record["job"] = by_key[key]
        collisions[(record["category"], record["year"], record["month"], stem.lower(), suffix)].add(record["image_url"])

    for job in by_key.values():
        group = (job.category, job.year, job.month, job.stem.lower(), job.suffix)
        job.collision = len(collisions[group]) > 1
    return list(by_key.values())


def valid_image(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        if path.suffix.lower() == ".svg":
            return b"<svg" in path.read_bytes()[:4096]
        with Image.open(path) as image:
            image.verify()
        return True
    except (OSError, ValueError, UnidentifiedImageError):
        return False


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def existing_path(job: ImageJob) -> Path | None:
    suffixes = [job.suffix] if job.suffix else CONTENT_TYPE_SUFFIXES.values()
    for suffix in suffixes:
        path = job.directory / f"{job.base_name}{suffix}"
        if valid_image(path):
            return path
    return None


def response_suffix(job: ImageJob, content_type: str) -> str:
    if job.suffix:
        return job.suffix
    return CONTENT_TYPE_SUFFIXES.get(content_type.split(";", 1)[0].strip().lower(), "")


def verify_download(data: bytes, suffix: str) -> None:
    if not data:
        raise ValueError("Empty image response")
    if suffix == ".svg":
        if b"<svg" not in data[:4096]:
            raise ValueError("Response is not an SVG")
        return
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except (OSError, ValueError, UnidentifiedImageError) as error:
        raise ValueError("Response is not a readable image") from error


def save_image(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path, suffix=".part") as temporary:
        temporary.write_bytes(data)


def reuse_image(job: ImageJob) -> bool:
    cached = existing_path(job)
    if cached:
        job.path = cached
        job.digest = file_hash(cached)
        job.status = "Reused"
        return True
    return False


async def download_job(job: ImageJob, session: aiohttp.ClientSession, semaphore: asyncio.Semaphore) -> ImageJob:
    if reuse_image(job):
        return job

    last_error = ""
    async with semaphore:
        for attempt in range(3):
            try:
                async with session.get(job.url) as response:
                    if response.status in RETRYABLE_STATUSES:
                        response.raise_for_status()
                    response.raise_for_status()
                    content_type = response.headers.get("Content-Type", "")
                    suffix = response_suffix(job, content_type)
                    if not suffix:
                        raise ValueError(f"Unknown image type: {content_type or 'none'}")
                    data = await response.read()
                    verify_download(data, suffix)
                    path = job.directory / f"{job.base_name}{suffix}"
                    save_image(path, data)
                    job.path = path
                    job.digest = hashlib.sha256(data).hexdigest()
                    job.status = "Downloaded"
                    return job
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                last_error = str(error)
                if isinstance(error, aiohttp.ClientResponseError) and error.status not in RETRYABLE_STATUSES:
                    break
                if attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
        job.status = "Failed"
        job.error = last_error
        return job


async def obtain_images(jobs: list[ImageJob], offline: bool = False) -> None:
    print(f"Checking {len(jobs)} distinct images...", flush=True)
    if offline:
        reused = 0
        for count, job in enumerate(jobs, start=1):
            if reuse_image(job):
                reused += 1
            else:
                job.status = "Missing (offline)"
            if count % PROGRESS_EVERY == 0 or count == len(jobs):
                print(
                    f"Images checked: {count}/{len(jobs)}; "
                    f"reused {reused}, missing {count - reused}",
                    flush=True,
                )
        return

    timeout = aiohttp.ClientTimeout(total=45, connect=15, sock_read=30)
    connector = aiohttp.TCPConnector(limit=CONCURRENT_DOWNLOADS)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; IndymediaXplained/1.0)"}
    semaphore = asyncio.Semaphore(CONCURRENT_DOWNLOADS)
    async with aiohttp.ClientSession(
        timeout=timeout, connector=connector, headers=headers
    ) as session:
        checked = 0
        counts = {"Reused": 0, "Downloaded": 0, "Failed": 0}
        for start in range(0, len(jobs), 500):
            tasks = [
                download_job(job, session, semaphore)
                for job in jobs[start:start + 500]
            ]
            for completed in asyncio.as_completed(tasks):
                job = await completed
                checked += 1
                counts[job.status] += 1
                if checked % PROGRESS_EVERY == 0 or checked == len(jobs):
                    print(
                        f"Images checked: {checked}/{len(jobs)}; "
                        f"downloaded {counts['Downloaded']}, reused {counts['Reused']}, "
                        f"failed {counts['Failed']}",
                        flush=True,
                    )


def thumbnail(path: Path) -> io.BytesIO | None:
    try:
        with Image.open(path) as image:
            image.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
            if image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=55)
            buffer.seek(0)
            return buffer
    except (OSError, ValueError, UnidentifiedImageError):
        return None


def export_category_workbook(category: str, records: list[ImageRecord]) -> None:
    IMAGE_EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    output_path = IMAGE_EXCEL_DIR / f"{category}.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Images"
    sheet.append([
        "Preview", "Article URL", "Posted date", "Category", "Description",
        "Image file", "Image URL", "Same image as row",
    ])
    sheet.freeze_panes = "A2"
    widths = [15, 56, 15, 27, 55, 58, 65, 20]
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True)

    first_row_by_hash: dict[str, int] = {}
    for record in records:
        job = record["job"]
        first_row = first_row_by_hash.get(job.digest) if job.digest else None
        row_number = sheet.max_row + 1
        if job.digest and first_row is None:
            first_row_by_hash[job.digest] = row_number
        relative_path = (
            Path(os.path.relpath(job.path, output_path.parent)).as_posix()
            if job.path else ""
        )
        sheet.append([
            "Open image" if job.path else "",
            record["article_url"],
            record["posted"],
            record["category"],
            ("'" + record["description"] if record["description"].startswith("=") else record["description"]),
            relative_path,
            record["image_url"],
            first_row,
        ])
        sheet.row_dimensions[row_number].height = 54 if job.path else 22
        sheet.cell(row_number, 3).number_format = "yyyy-mm-dd"
        sheet.cell(row_number, 5).alignment = Alignment(vertical="center", wrap_text=True)
        for column in (1, 2, 6, 7):
            cell = sheet.cell(row_number, column)
            if column in (1, 6) and job.path:
                cell.hyperlink = relative_path
            elif column in (2, 7):
                cell.hyperlink = record["article_url"] if column == 2 else record["image_url"]
            if cell.hyperlink:
                cell.font = Font(name="Arial", size=10, color="0563C1", underline="single")
        if job.path:
            preview = thumbnail(job.path)
            if preview:
                image = ExcelImage(preview)
                image.anchor = f"A{row_number}"
                sheet.add_image(image)
        if (row_number - 1) % 500 == 0 or row_number - 1 == len(records):
            print(
                f"{category}: workbook rows prepared {row_number - 1}/{len(records)}",
                flush=True,
            )

    sheet.auto_filter.ref = f"A1:H{sheet.max_row}"
    with atomic_output(output_path, prefix=f"{category}.", suffix=".xlsx") as temporary:
        print(f"Saving workbook to {output_path}", flush=True)
        workbook.save(temporary)
    print(f"Saved {sheet.max_row - 1} image records to {output_path}", flush=True)


def export_workbooks(records: list[ImageRecord]) -> None:
    by_category: defaultdict[str, list[ImageRecord]] = defaultdict(list)
    for record in records:
        by_category[record["category"]].append(record)
    for category, category_records in sorted(by_category.items()):
        export_category_workbook(category, category_records)


def main() -> None:
    parser = argparse.ArgumentParser(prog=Path(__file__).name, description=__doc__)
    parser.add_argument(
        "--offline", action="store_true",
        help="Build the workbook from already-downloaded images without network requests",
    )
    args = parser.parse_args()
    records = collect_records()
    if not records:
        print("No original-article images found in saved HTML")
        return
    jobs = prepare_jobs(records)
    print(
        f"Found {len(jobs)} distinct image jobs from {len(records)} article-image references",
        flush=True,
    )
    asyncio.run(obtain_images(jobs, offline=args.offline))
    export_workbooks(records)


if __name__ == "__main__":
    main()
