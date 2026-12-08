"""Collect article URLs from the dated archive pages, one CSV per category."""

import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import asyncio
import csv
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

from aiohttp import ClientSession
from bs4 import BeautifulSoup

from src.files import atomic_output
from src.paths import URL_CSV_DIR, sanitize_category
from src.scraping.indymedia_archive import (
    ARCHIVE_URL_TEMPLATE,
    ARTICLE_URL_PATTERN,
    CATEGORY_CONFIG,
    CategoryConfig,
)
from src.scraping.network import fetch_html_from_url, make_session


PAGE_WORKERS: int = 20


def extract_article_urls(html: str, archive_url: str) -> list[str]:
    """Normalize links from one archive page and keep only article URLs."""
    soup = BeautifulSoup(html, "lxml")
    urls: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href")
        if not isinstance(href, str):
            continue
        href = re.sub(r'["\'\u0093\u0094]', "", href.strip())
        try:
            parsed = urlsplit(urljoin(archive_url, href))
            host = parsed.hostname.lower() if parsed.hostname else ""
        except ValueError:
            continue
        if host.startswith("www."):
            host = host[4:]
        if host == "argentina.linefeed.org":
            host = "argentina.indymedia.org"
        if host == "archivo.argentina.indymedia.org" and parsed.path.startswith("/news/"):
            host = "argentina.indymedia.org"
        if host != "argentina.indymedia.org":
            continue
        url = urlunsplit(("https", host, parsed.path.rstrip("/"), "", ""))
        if ARTICLE_URL_PATTERN.fullmatch(url):
            urls.add(url)
    return sorted(urls)


async def scrape_page(session: ClientSession, semaphore: asyncio.Semaphore, category_id: int, page: int) -> tuple[int, list[str]]:
    archive_url = ARCHIVE_URL_TEMPLATE.format(category_id=category_id, page=page)
    async with semaphore:
        html = await fetch_html_from_url(session, archive_url)
    return page, extract_article_urls(html, archive_url)


def save_category_csv(category_name: str, page_results: list[tuple[int, list[str]]]) -> int:
    """Replace a category CSV only after all of its pages were fetched."""
    safe_name = sanitize_category(category_name)
    destination = URL_CSV_DIR / f"urls_{safe_name}.csv"
    URL_CSV_DIR.mkdir(parents=True, exist_ok=True)
    with atomic_output(destination) as temporary:
        with temporary.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["url", "page"])
            seen: set[str] = set()
            for page, urls in sorted(page_results):
                for url in urls:
                    if url not in seen:
                        writer.writerow([url, page])
                        seen.add(url)
    return len(seen)


async def scrape_category(
    session: ClientSession,
    semaphore: asyncio.Semaphore,
    category_id: int,
    config: CategoryConfig,
) -> bool:
    name = config["name"]
    pages = config["pages"]
    print(f"Scraping {name}: {pages} archive pages", flush=True)
    tasks = {
        asyncio.create_task(scrape_page(session, semaphore, category_id, page))
        for page in range(1, pages + 1)
    }
    pending = tasks
    results: list[tuple[int, list[str]]] = []
    failures: list[Exception] = []
    completed = 0
    links_found = 0
    last_report = 0
    try:
        while pending:
            done, pending = await asyncio.wait(
                pending, timeout=20, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                completed += 1
                try:
                    page_result = task.result()
                    results.append(page_result)
                    links_found += len(page_result[1])
                except Exception as error:
                    failures.append(error)
            if completed - last_report >= 10 or not done or not pending:
                print(
                    f"{name}: {completed}/{pages} pages checked, "
                    f"{links_found} links found, {len(failures)} failed",
                    flush=True,
                )
                last_report = completed
    finally:
        if pending:
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    if failures:
        print(f"FAILED {name}: {len(failures)} pages; existing CSV kept")
        for error in failures[:5]:
            print(f"  {error}")
        return False
    if not any(urls for _page, urls in results):
        print(f"FAILED {name}: no article URLs found; existing CSV kept")
        return False
    count = save_category_csv(name, results)
    print(f"Saved {count} unique article URLs for {name}")
    return True


async def main() -> None:
    semaphore = asyncio.Semaphore(PAGE_WORKERS)
    failed_categories: list[str] = []
    async with make_session(
        connection_limit=PAGE_WORKERS,
        connection_limit_per_host=PAGE_WORKERS,
    ) as session:
        for category_id, config in CATEGORY_CONFIG.items():
            if not await scrape_category(session, semaphore, category_id, config):
                failed_categories.append(config["name"])

    if failed_categories:
        raise RuntimeError("Incomplete categories: " + ", ".join(failed_categories))


if __name__ == "__main__":
    asyncio.run(main())
