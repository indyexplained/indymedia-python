import asyncio
import aiohttp
import re
import csv

from pathlib import Path
from urllib.parse import urlparse, urlunparse
from bs4 import BeautifulSoup
from path_config import URL_CSV_DIR


from network import make_session, fetch_html_from_url
from indymedia_archive import (
    ARTICLE_URL_PATTERN,
    MIRROR_ARTICLE_URL_PATTERN,
    CATEGORY_CONFIG,
    ARCHIVE_URL_TEMPLATE,
)


PAGE_WORKERS = 20



# Paths



URL_CSV_DIR.mkdir(
    parents=True,
    exist_ok=True
)


csv_lock = asyncio.Lock()



# Parsing


def extract_urls(html: str) -> list[str]:

    soup = BeautifulSoup(
        html,
        "lxml"
    )

    return [
        a["href"].strip() # type: ignore
        for a in soup.find_all("a", href=True)
        if isinstance(a["href"], str)
    ]



def clean_urls(urls: list[str]) -> list[str]:

    cleaned = []

    for url in urls:

        url = re.sub(
            r'["\'\u0093\u0094]',
            "",
            url.strip()
        )

        if url:
            cleaned.append(url)

    return cleaned



def normalize_urls(
    urls: list[str],
):

    normalized = []

    for url in urls:

        parsed = urlparse(url)

        netloc = parsed.netloc.lower()


        if netloc.startswith("www."):
            netloc = netloc[4:]


        if netloc == "argentina.linefeed.org":
            netloc = "argentina.indymedia.org"


        if netloc.endswith(":80"):
            netloc = netloc[:-3]

        elif netloc.endswith(":443"):
            netloc = netloc[:-4]


        normalized.append(
            urlunparse(
                (
                    "https",
                    netloc,
                    parsed.path.rstrip("/"),
                    "",
                    "",
                    "",
                )
            )
        )


    return normalized



def filter_urls(urls):

    return [
        url
        for url in urls
        if (
            ARTICLE_URL_PATTERN.fullmatch(url)
            or
            MIRROR_ARTICLE_URL_PATTERN.fullmatch(url)
        )
    ]



def deduplicate_urls(urls):

    return list(set(urls))



# CSV


def create_csv(path: Path):

    if path.exists():
        return


    with open(
        path,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.writer(f)

        writer.writerow(
            [
                "url",
                "page"
            ]
        )



async def write_urls_to_csv(
    urls,
    page,
    category,
):

    safe = (
        category
        .replace("/", "_")
        .replace(" ", "_")
    )


    path = URL_CSV_DIR / (
        f"urls_{safe}.csv"
    )


    create_csv(path)


    async with csv_lock:

        with open(
            path,
            "a",
            newline="",
            encoding="utf-8"
        ) as f:

            writer = csv.writer(f)

            for url in urls:

                writer.writerow(
                    [
                        url,
                        page
                    ]
                )



# Scraping


async def scrape_page(
    session: aiohttp.ClientSession,
    category_id: int,
    category_name: str,
    page: int,
):

    url = ARCHIVE_URL_TEMPLATE.format(
        category_id=category_id,
        page=page,
    )


    html = await fetch_html_from_url(
        session,
        url
    )


    urls = extract_urls(html)

    urls = clean_urls(urls)

    urls = normalize_urls(urls)

    urls = filter_urls(urls)

    urls = deduplicate_urls(urls)


    if urls:

        await write_urls_to_csv(
            urls,
            page,
            category_name,
        )



# Workers


async def page_worker(
    worker_id: int,
    queue: asyncio.Queue,
    session: aiohttp.ClientSession,
):

    while True:

        category_id, category_name, page = await queue.get()


        try:

            await scrape_page(
                session,
                category_id,
                category_name,
                page,
            )


            print(
                f"Worker {worker_id}: "
                f"{category_name} page {page}"
            )


        except Exception as e:

            print(
                f"Worker {worker_id} failed "
                f"{category_name} page {page}: {e}"
            )


        finally:

            queue.task_done()




# Main

async def main():

    session = make_session()


    queue = asyncio.Queue()


    # Create page jobs

    for category_id, config in CATEGORY_CONFIG.items():

        for page in range(
            1,
            config["pages"] + 1
        ):

            await queue.put(
                (
                    category_id,
                    config["name"],
                    page,
                )
            )


    workers = [

        asyncio.create_task(
            page_worker(
                i,
                queue,
                session
            )
        )

        for i in range(PAGE_WORKERS)

    ]


    await queue.join()


    for worker in workers:
        worker.cancel()


    await session.close()



if __name__ == "__main__":

    asyncio.run(main())