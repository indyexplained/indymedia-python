import asyncio
import csv
from pathlib import Path
from urllib.parse import urlparse

import aiohttp

from network import make_session, fetch_html_from_url
from indymedia_archive import CATEGORY_CONFIG
from path_config import (HTML_DIR, URL_CSV_DIR)



# Config


FILE_NAMING_TEMPLATE = "{year}_{month}_{article_id}.html"

START_DATE = "2002-01"
END_DATE = "2018-12"

CONCURRENT_DOWNLOADS = 30



# URL parsing


def parse_article_url(url: str):

    parts = (
        urlparse(url)
        .path
        .strip("/")
        .split("/")
    )

    if len(parts) < 4:
        return None

    try:

        year = parts[1]
        month = parts[2]
        article_id = parts[3].removesuffix(".php")

        return year, month, article_id

    except Exception:

        return None



# Logging


def log_failed_url(url: str):

    with open(
        "failed_urls.txt",
        "a",
        encoding="utf-8",
    ) as file:

        file.write(
            url + "\n"
        )



# Download worker


async def download_worker(
    worker_id: int,
    queue: asyncio.Queue,
    session: aiohttp.ClientSession,
    stats: dict,
):

    while True:

        item = await queue.get()

        if item is None:

            queue.task_done()
            break


        url, output_path = item


        try:

            if output_path.exists():

                stats["skipped"] += 1
                continue


            print(
                f"Worker {worker_id}: {url}"
            )


            try:

                html = await asyncio.wait_for(
                    fetch_html_from_url(
                        session,
                        url,
                    ),
                    timeout=30,
                )


            except asyncio.TimeoutError:

                print(
                    f"TIMEOUT: {url}"
                )

                stats["failed"] += 1
                log_failed_url(url)

                continue



            if not html:

                print(
                    f"EMPTY: {url}"
                )

                stats["failed"] += 1
                log_failed_url(url)

                continue



            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )


            output_path.write_text(
                html,
                encoding="utf-8",
            )


            stats["done"] += 1



        except Exception as error:

            print(
                f"FAILED {url}: {error}"
            )

            stats["failed"] += 1
            log_failed_url(url)



        finally:

            stats["processed"] += 1

            queue.task_done()


            if stats["processed"] % 100 == 0:

                print(
                    "[progress]",
                    stats,
                )




# CSV producer


async def queue_category_urls(
    category_name: str,
    queue: asyncio.Queue,
):
    category_name = category_name.replace("/", "_").replace(" ", "_")
    csv_path = URL_CSV_DIR / f"urls_{category_name}.csv"


    if not csv_path.exists():

        print(
            f"Missing CSV: {csv_path}"
        )

        return



    output_dir = HTML_DIR / category_name

    with csv_path.open(
        "r",
        newline="",
        encoding="utf-8",
    ) as file:


        reader = csv.reader(file)

        next(
            reader,
            None,
        )


        for row in reader:


            if not row:
                continue


            url = row[0]


            parsed = parse_article_url(url)

            if not parsed:
                continue


            year, month, article_id = parsed


            date = f"{year}-{month}"


            if not (
                START_DATE
                <= date
                <= END_DATE
            ):

                continue



            filename = FILE_NAMING_TEMPLATE.format(
                year=year,
                month=month,
                article_id=article_id,
            )


            output_path = (
                output_dir /
                filename
            )


            await queue.put(
                (
                    url,
                    output_path,
                )
            )




# Main


async def main():

    queue = asyncio.Queue(
        maxsize=1000
    )


    stats = {
        "done": 0,
        "failed": 0,
        "skipped": 0,
        "processed": 0,
    }


    timeout = aiohttp.ClientTimeout(
        total=60,
        connect=10,
        sock_read=30,
    )


    connector = aiohttp.TCPConnector(
        limit=CONCURRENT_DOWNLOADS,
        limit_per_host=CONCURRENT_DOWNLOADS,
    )


    async with aiohttp.ClientSession(
        timeout=timeout,
        connector=connector,
    ) as session:


        workers = [

            asyncio.create_task(
                download_worker(
                    i,
                    queue,
                    session,
                    stats,
                )
            )

            for i in range(CONCURRENT_DOWNLOADS)

        ]


        producers = [

            queue_category_urls(
                config["name"],
                queue,
            )

            for config in CATEGORY_CONFIG.values()

        ]


        await asyncio.gather(
            *producers
        )


        await queue.join()



        for _ in workers:

            await queue.put(None)



        await asyncio.gather(
            *workers
        )


    print("\nFINAL STATS")

    print(stats)



async def debug_download():
    url = "https://argentina.indymedia.org/news/2005/03/275355.php"

    async with make_session() as session:
        html = await fetch_html_from_url(session, url)

    output = Path("debug.html")
    output.write_text(html, encoding="utf-8")

    print(f"Saved to {output.resolve()}")

DEBUG = False
if __name__ == "__main__":
    if DEBUG:
        target_url = "https://argentina.indymedia.org/news/2005/03/275355.php"

        asyncio.run(debug_download())
        
    else:
        asyncio.run(main())
    