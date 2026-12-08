import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio

from bs4 import BeautifulSoup
from src.scraping.network import make_session, fetch_html_from_url, ClientSession
from src.scraping.indymedia_archive import (
    CATEGORY_CONFIG,
    CategoryConfig,
    ARCHIVE_URL_TEMPLATE,
)


START_PAGE : int = 1
WORKER_COUNT : int = 5


def is_archive_page_empty(html: str) -> bool:


    soup = BeautifulSoup(
        html,
        "lxml"
    )

    content = soup.find(
        "div",
        class_="content"
    )

    if not content:
        return True

    titles = content.select(
        "h3.titulo a"
    )

    blurbs = content.find_all(
        "div",
        class_="blurb"
    )

    tables = content.find_all(
        "table"
    )

    return not (
        titles
        or blurbs
        or tables
    )


async def discover_category(
    session: ClientSession,
    category_id: int,
    category_name: str,
) -> int:

    page = START_PAGE

    while True:

        url = ARCHIVE_URL_TEMPLATE.format(
            category_id=category_id,
            page=page,
        )

        try:

            html = await fetch_html_from_url(
                session,
                url,
            )

        except Exception as error:

            print(
                f"{category_name} page {page} failed: {error}"
            )

            return page - 1


        if is_archive_page_empty(html):

            return page - 1


        print(
            f"{category_name}: checked page {page}"
        )

        page += 1



async def category_worker(
    worker_id: int,
    queue: asyncio.Queue[tuple[int, str]],
    session: ClientSession,
    results: dict[int, CategoryConfig],
) -> None:

    while True:

        category_id, category_name = await queue.get()

        try:

            print(
                f"Worker {worker_id} started {category_name}"
            )


            pages = await discover_category(
                session,
                category_id,
                category_name,
            )


            results[category_id] = {
                "name": category_name,
                "pages": pages,
            }


            print(
                f"Worker {worker_id} finished "
                f"{category_name}: {pages} pages"
            )


        except Exception as error:

            print(
                f"Worker {worker_id} failed "
                f"{category_name}: {error}"
            )


        finally:

            queue.task_done()



async def discover_categories(session: ClientSession) -> dict[int, CategoryConfig]:
    queue: asyncio.Queue[tuple[int, str]] = asyncio.Queue()

    results: dict[int, CategoryConfig] = {}


    # Create discovery jobs

    for category_id, config in CATEGORY_CONFIG.items():

        await queue.put(
            (
                category_id,
                config["name"],
            )
        )


    # Start workers

    worker_tasks = [

        asyncio.create_task(
            category_worker(
                worker_id,
                queue,
                session,
                results,
            )
        )

        for worker_id in range(WORKER_COUNT)

    ]


    try:
        await queue.join()
    finally:
        for task in worker_tasks:
            task.cancel()
        await asyncio.gather(*worker_tasks, return_exceptions=True)

    return results


def print_category_config(results: dict[int, CategoryConfig]) -> None:
    print(
        "\nCATEGORY_CONFIG = {"
    )


    for category_id, data in sorted(results.items()):

        print(
            f"    {category_id}: {{"
        )

        print(
            f"        'name': '{data['name']}',"
        )

        print(
            f"        'pages': {data['pages']},"
        )

        print(
            "    },"
        )


    print("}")


async def main() -> None:
    async with make_session() as session:
        results = await discover_categories(session)
    print_category_config(results)


if __name__ == "__main__":

    asyncio.run(main())