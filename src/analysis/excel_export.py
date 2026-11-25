import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from collections.abc import Sequence
from datetime import datetime
from typing import TypedDict

import openpyxl
from openpyxl.utils import get_column_letter

from src.analysis.models import Article, ArticlePart, LanguageCategory

type CellValue = str | int | datetime | None


class SheetConfig(TypedDict):
    name: str
    word_label: str


DEFAULT_OUTPUT_COLUMNS: tuple[str, ...] = (
    "filename",
    "article_name",
    "date",
    "word",
    "count",
    "content_type",
    "user",
)

COLUMN_LABELS: dict[str, str] = {
    "filename": "Filename",
    "article_name": "Name of Article",
    "date": "Date",
    "count": "Count",
    "content_type": "Content Type",
    "user": "User",
}



SHEET_CONFIG: dict[LanguageCategory, SheetConfig] = {
    "X": {"name": "X uses", "word_label": "X word"},
    "AT": {"name": "@ uses", "word_label": "@ word"},
}


def validate_output_columns(output_columns: Sequence[str]) -> None:
    unknown_columns = set(output_columns) - set(DEFAULT_OUTPUT_COLUMNS)
    if unknown_columns:
        unknown = ", ".join(sorted(unknown_columns))
        raise ValueError(f"Unknown output columns: {unknown}")
    if not output_columns:
        raise ValueError("At least one output column must be enabled")


def headers_for_sheet(output_columns: Sequence[str], word_label: str) -> list[str]:
    return [
        word_label if column == "word" else COLUMN_LABELS[column]
        for column in output_columns
    ]


def create_category_workbook(
    output_columns: Sequence[str] = DEFAULT_OUTPUT_COLUMNS,
) -> openpyxl.Workbook:
    validate_output_columns(output_columns)
    workbook = openpyxl.Workbook()
    active = workbook.active
    assert active is not None
    workbook.remove(active)

    for config in SHEET_CONFIG.values():
        sheet = workbook.create_sheet(config["name"])
        sheet.freeze_panes = "A2"
        sheet.append(
            headers_for_sheet(
                output_columns,
                config["word_label"],
            )
        )
        sheet.auto_filter.ref = (
            f"A1:{get_column_letter(len(output_columns))}1"
        )
    return workbook


def usage_row_values(article: Article, part: ArticlePart, word: str, count: int) -> dict[str, CellValue]:
    return {
        "filename": article["file"].name,
        "article_name": article["title"],
        "date": part["date"],
        "word": word,
        "count": count,
        "content_type": part["content_type"],
        "user": part["user"],
    }


def add_article_usage_rows(
    workbook: openpyxl.Workbook,
    article: Article,
    output_columns: Sequence[str] = DEFAULT_OUTPUT_COLUMNS,
) -> None:
    validate_output_columns(output_columns)

    for pattern_category, config in SHEET_CONFIG.items():
        sheet = workbook[config["name"]]
        for part in article["parts"]:
            counts = part["matches"][pattern_category]["count"]
            for word, count in sorted(counts.items()):
                values = usage_row_values(
                    article,
                    part,
                    word,
                    count,
                )
                sheet.append(
                    [values[column] for column in output_columns]
                )


def format_category_workbook(
    workbook: openpyxl.Workbook,
    output_columns: Sequence[str] = DEFAULT_OUTPUT_COLUMNS,
) -> None:
    widths = {
        "filename": 24,
        "article_name": 55,
        "date": 13,
        "word": 24,
        "count": 10,
        "content_type": 16,
        "user": 28,
    }
 
    for sheet in workbook.worksheets:
        sheet.auto_filter.ref = (
            f"A1:{get_column_letter(len(output_columns))}"
            f"{max(sheet.max_row, 1)}"
        )
        for index, column in enumerate(output_columns, start=1):
            letter = get_column_letter(index)
            if column == "date":
                for cell in sheet[letter][1:]:
                    cell.number_format = "yyyy-mm-dd"
            sheet.column_dimensions[letter].width = widths[column]


def export_category_workbook(
    workbook: openpyxl.Workbook,
    path: Path,
    output_columns: Sequence[str] = DEFAULT_OUTPUT_COLUMNS,
) -> None:
    format_category_workbook(workbook, output_columns)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
