"""Download article HTML from the category URL CSVs."""

import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import asyncio
import csv
from typing import TypedDict
from urllib.parse import urlparse

from aiohttp import ClientSession

from src.files import atomic_output
from src.paths import HTML_DIR, URL_CSV_DIR, sanitize_category
from src.scraping.charset import update_charset_meta
from src.scraping.indymedia_archive import ARTICLE_URL_PATTERN, CATEGORY_CONFIG, MIRROR_ARTICLE_URL_PATTERN
from src.scraping.network import fetch_html_from_url, make_session


type DownloadQueue = asyncio.Queue[tuple[str, Path] | None]


class DownloadStats(TypedDict):
    downloaded: int
    skipped: int
    processed: int
    queued: int
    failed_urls: list[str]


START_DATE: str = "2002-01"
END_DATE: str = "2018-12"
CONCURRENT_DOWNLOADS: int = 30


def article_path(category_name: str, url: str) -> Path | None:
    if not (ARTICLE_URL_PATTERN.fullmatch(url) or MIRROR_ARTICLE_URL_PATTERN.fullmatch(url)):
        return None
    parts = urlparse(url).path.strip("/").split("/")
    year, month, article_file = parts[1:4]
    if not START_DATE <= f"{year}-{month}" <= END_DATE:
        return None
    article_id = article_file[:-4]  # Strip .php (already checked by the URL pattern).
    safe_category = sanitize_category(category_name)
    return HTML_DIR / safe_category / f"{year}_{month}_{article_id}.html"


def save_html(path: Path, html: str) -> None:
    """Keep interrupted downloads from leaving a seemingly complete HTML file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary:
        temporary.write_text(update_charset_meta(html), encoding="utf-8")


async def download_worker(queue: DownloadQueue, session: ClientSession, stats: DownloadStats) -> None:
    while True:
        item = await queue.get()
        try:
            if item is None:
                return
            url, output_path = item
            if output_path.is_file() and output_path.stat().st_size:
                stats["skipped"] += 1
                continue
            html = await fetch_html_from_url(session, url)
            if not html.strip():
                raise ValueError("Empty article HTML")
            save_html(output_path, html)
            stats["downloaded"] += 1
        except Exception as error:
            assert item is not None
            stats["failed_urls"].append(item[0])
            print(f"FAILED {item[0]}: {error}", flush=True)
        finally:
            if item is not None:
                stats["processed"] += 1
                if stats["processed"] == 1 or stats["processed"] % 50 == 0:
                    print_progress(stats, queue.qsize())
            queue.task_done()


def print_progress(stats: DownloadStats, waiting: int) -> None:
    print(
        f"Articles: {stats['processed']}/{stats['queued']} queued so far; "
        f"downloaded {stats['downloaded']}, already present {stats['skipped']}, "
        f"failed {len(stats['failed_urls'])}, waiting {waiting}",
        flush=True,
    )


async def report_progress(queue: DownloadQueue, stats: DownloadStats) -> None:
    while True:
        await asyncio.sleep(20)
        print_progress(stats, queue.qsize())


async def queue_category(category_name: str, queue: DownloadQueue, stats: DownloadStats) -> bool:
    safe_category = sanitize_category(category_name)
    csv_path = URL_CSV_DIR / f"urls_{safe_category}.csv"
    if not csv_path.is_file():
        print(f"Missing URL list: {csv_path}", flush=True)
        return False

    print(f"Reading URL list for {category_name}", flush=True)
    seen_paths: set[Path] = set()
    with csv_path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or "url" not in reader.fieldnames:
            raise ValueError(f"URL column missing in {csv_path}")
        for row in reader:
            url = (row.get("url") or "").strip()
            path = article_path(category_name, url)
            if path is None or path in seen_paths:
                continue
            seen_paths.add(path)
            stats["queued"] += 1
            await queue.put((url, path))
    print(f"Queued {len(seen_paths)} articles for {category_name}", flush=True)
    return True


async def download_categories(session: ClientSession) -> tuple[DownloadStats, list[str]]:
    queue: DownloadQueue = asyncio.Queue(maxsize=1000)
    stats: DownloadStats = {"downloaded": 0, "skipped": 0, "processed": 0, "queued": 0, "failed_urls": []}
    missing_categories: list[str] = []
    workers = [
        asyncio.create_task(download_worker(queue, session, stats))
        for _ in range(CONCURRENT_DOWNLOADS)
    ]
    progress_task = asyncio.create_task(report_progress(queue, stats))
    try:
        for config in CATEGORY_CONFIG.values():
            if not await queue_category(config["name"], queue, stats):
                missing_categories.append(config["name"])
        await queue.join()
        for _ in workers:
            await queue.put(None)
        await asyncio.gather(*workers)
    finally:
        progress_task.cancel()
        for worker in workers:
            worker.cancel()
        await asyncio.gather(progress_task, *workers, return_exceptions=True)

    return stats, missing_categories


def finish_download(stats: DownloadStats, missing_categories: list[str]) -> None:
    if stats["failed_urls"]:
        with Path("failed_urls.txt").open("a", encoding="utf-8") as file:
            for url in stats["failed_urls"]:
                file.write(url + "\n")
    print_progress(stats, waiting=0)
    if missing_categories or stats["failed_urls"]:
        raise RuntimeError(
            f"Article download incomplete: {len(missing_categories)} missing category CSVs, "
            f"{len(stats['failed_urls'])} failed URLs"
        )


async def main() -> None:
    async with make_session(
        connection_limit=CONCURRENT_DOWNLOADS,
        connection_limit_per_host=CONCURRENT_DOWNLOADS,
    ) as session:
        stats, missing_categories = await download_categories(session)
    finish_download(stats, missing_categories)


if __name__ == "__main__":
    asyncio.run(main())
