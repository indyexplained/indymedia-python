import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import os
from collections.abc import Collection, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed

from openpyxl import Workbook

from src.analysis.models import CategorizedArticle

from src.analysis.article_parser import parse_article
from src.analysis.excel_export import (
    DEFAULT_OUTPUT_COLUMNS,
    add_article_usage_rows,
    create_category_workbook,
    export_category_workbook,
)
from src.paths import EXCEL_DIR, HTML_DIR

 
# None analyzes every directory under data/html. To select categories, use a
# collection such as {"Alto_Valle", "Genero"}.
CATEGORIES_TO_ANALYZE: Collection[str] | None = None

# Remove or reorder entries to control the columns written to both sheets.
# Available values: filename, article_name, date, word, count, content_type,
# and user.
OUTPUT_COLUMNS: Sequence[str] = DEFAULT_OUTPUT_COLUMNS

DEDUPLICATE_ARTICLES: bool = True


def available_categories() -> list[str]:
    if not HTML_DIR.exists():
        return []
    return sorted(
        directory.name
        for directory in HTML_DIR.iterdir()
        if directory.is_dir()
    )


def selected_categories() -> list[str]:
    available = available_categories()
    if CATEGORIES_TO_ANALYZE is None:
        return available

    requested = list(dict.fromkeys(CATEGORIES_TO_ANALYZE))
    missing = sorted(set(requested) - set(available))
    if missing:
        raise ValueError(
            "Unknown HTML categories: " + ", ".join(missing)
        )
    return sorted(requested)


def parse_worker(job: tuple[str, Path]) -> CategorizedArticle:
    category_name, file_path = job
    article = parse_article(file_path)
    return {**article, "archive_categories": {category_name}}


def collect_jobs(categories: Iterable[str]) -> list[tuple[str, Path]]:
    jobs: list[tuple[str, Path]] = []
    for category_name in categories:
        category_dir = HTML_DIR / category_name
        print(f"Queueing {category_name}...")
        for html_file in category_dir.glob("*.html"):
            jobs.append((category_name, html_file))
    return jobs


def deduplicate_articles(articles: Iterable[CategorizedArticle]) -> list[CategorizedArticle]:
    merged: dict[str, CategorizedArticle] = {}
    for article in articles:
        key = article["file"].name
        if key not in merged:
            merged[key] = article
        else:
            merged[key]["archive_categories"].update(
                article["archive_categories"]
            )
    return list(merged.values())


def build_category_workbooks(
    categories: Iterable[str],
    articles: Iterable[CategorizedArticle],
    output_columns: Sequence[str] = OUTPUT_COLUMNS,
) -> dict[str, Workbook]:
    workbooks = {
        category: create_category_workbook(output_columns)
        for category in categories
    }
    for article in articles:
        for category in article["archive_categories"]:
            if category in workbooks:
                add_article_usage_rows(
                    workbooks[category],
                    article,
                    output_columns,
                )

    return workbooks


def export_category_workbooks(
    workbooks: dict[str, Workbook],
    output_columns: Sequence[str] = OUTPUT_COLUMNS,
) -> list[Path]:
    output_paths: list[Path] = []
    for category, workbook in workbooks.items():
        output_path = EXCEL_DIR / f"{category}.xlsx"
        export_category_workbook(
            workbook,
            output_path,
            output_columns,
        )
        output_paths.append(output_path)
    return output_paths


def parse_jobs(jobs: Sequence[tuple[str, Path]]) -> tuple[list[CategorizedArticle], int]:
    workers = os.cpu_count() or 4
    print(
        f"\nProcessing {len(jobs)} files "
        f"using {workers} workers\n"
    )

    parsed_articles: list[CategorizedArticle] = []
    processed = 0
    failed = 0

    with ProcessPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(parse_worker, job)
            for job in jobs
        ]
        for future in as_completed(futures):
            try:
                parsed_articles.append(future.result())
            except Exception as error:
                failed += 1
                print("FAILED:", error)

            processed += 1
            if processed % 100 == 0:
                print(
                    f"Parsed {processed}/{len(jobs)} "
                    f"| Failed {failed}"
                )

    return parsed_articles, failed


def main() -> None:
    categories = selected_categories()
    if not categories:
        print("No categories selected")
        return

    jobs = collect_jobs(categories)
    if not jobs:
        print("No HTML files found")
        return

    parsed_articles, failed = parse_jobs(jobs)
    print("\nParsing complete")
    print(f"Article copies loaded: {len(parsed_articles)}")

    if DEDUPLICATE_ARTICLES:
        before = len(parsed_articles)
        parsed_articles = deduplicate_articles(parsed_articles)
        print(f"Deduplicated: {before} -> {len(parsed_articles)}")

    parsed_articles.sort(key=lambda article: article["file"].name)

    print("\nWriting Excel files...")
    workbooks = build_category_workbooks(
        categories,
        parsed_articles,
        OUTPUT_COLUMNS,
    )
    output_paths = export_category_workbooks(
        workbooks,
        OUTPUT_COLUMNS,
    )

    print("\nFinished")
    for output_path in output_paths:
        print(output_path)
    print(f"Failed: {failed}")


if __name__ == "__main__":
    main()
