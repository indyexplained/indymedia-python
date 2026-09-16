from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


DEFAULT_OUTPUT_COLUMNS = (
    "filename",
    "article_name",
    "date",
    "word",
    "count",
    "content_type",
    "user",
)

COLUMN_LABELS = {
    "filename": "Filename",
    "article_name": "Name of Article",
    "date": "Date",
    "count": "Count",
    "content_type": "Content Type",
    "user": "User",
}



SHEET_CONFIG = {
    "X": {"name": "X uses", "word_label": "X word"},
    "AT": {"name": "@ uses", "word_label": "@ word"},
}


def validate_output_columns(output_columns):
    unknown_columns = set(output_columns) - set(DEFAULT_OUTPUT_COLUMNS)
    if unknown_columns:
        unknown = ", ".join(sorted(unknown_columns))
        raise ValueError(f"Unknown output columns: {unknown}")
    if not output_columns:
        raise ValueError("At least one output column must be enabled")


def headers_for_sheet(output_columns, word_label):
    return [
        word_label if column == "word" else COLUMN_LABELS[column]
        for column in output_columns
    ]


def create_category_workbook(
    output_columns=DEFAULT_OUTPUT_COLUMNS,
):
    validate_output_columns(output_columns)
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)  # type: ignore[arg-type]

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


def usage_row_values(article, part, word, count):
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
    workbook,
    article,
    output_columns=DEFAULT_OUTPUT_COLUMNS,
):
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
    workbook,
    output_columns=DEFAULT_OUTPUT_COLUMNS,
):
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
    workbook,
    path: Path,
    output_columns=DEFAULT_OUTPUT_COLUMNS,
):
    format_category_workbook(workbook, output_columns)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
