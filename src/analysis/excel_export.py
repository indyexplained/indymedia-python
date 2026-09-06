import openpyxl

from collections import Counter

from openpyxl.utils import get_column_letter
from openpyxl.styles import PatternFill
from openpyxl.formatting.rule import CellIsRule

from filters import WORD_WHITELIST


HIGHLIGHT_FILL = PatternFill(
    fill_type="solid",
    start_color="FCFC7E",
    end_color="FCFC7E",
)



def create_workbook(categories):

    workbook = openpyxl.Workbook()

    workbook.remove(
        workbook.active # type: ignore 
    ) # remove default sheet


    article_sheets = {}
    word_sheets = {}
    word_counters = {}


    for category in categories:

        sheet = workbook.create_sheet(
            f"Articles {category}"
        )

        sheet.freeze_panes = "B2"


        words = sorted(
            WORD_WHITELIST.get(
                category,
                []
            )
        )


        sheet.append(
            [
                "File",
                "Title",
                "Categories",
                "Date",
                *words,
                "Total",
            ]
        )


        if words:

            sheet.conditional_formatting.add(
                f"E2:{get_column_letter(len(words)+4)}100000",
                CellIsRule(
                    operator="greaterThan",
                    formula=["0"],
                    fill=HIGHLIGHT_FILL,
                )
            )


        article_sheets[category] = sheet



        word_sheet = workbook.create_sheet(
            f"{category} Words"
        )

        word_sheet.freeze_panes = "B2"


        word_sheet.append(
            [
                "Word",
                "Count",
            ]
        )


        word_sheets[category] = word_sheet

        word_counters[category] = Counter()



    return (
        workbook,
        article_sheets,
        word_sheets,
        word_counters,
    )



def add_article_row(
    sheet,
    category,
    article,
):

    matches = article["matches"][category]["matches"]


    counts = Counter(
        matches
    )


    words = sorted(
        WORD_WHITELIST.get(
            category,
            []
        )
    )


    row = sheet.max_row + 1


    total_formula = (
        f"=SUM(E{row}:"
        f"{get_column_letter(len(words)+4)}{row})"
    )


    sheet.append(
        [
            article["file"].name,

            article["title"],

            article["archive_category"],

            article["date"],

            *[
                counts.get(
                    word.lower(),
                    0
                )
                for word in words
            ],

            total_formula,
        ]
    )



def update_word_counts(
    counters,
    article,
):

    for category, data in article["matches"].items():

        counters[category].update(
            data["matches"]
        )



def write_word_frequency(
    word_sheets,
    counters,
):

    for category, counter in counters.items():

        sheet = word_sheets[category]


        for word, count in counter.most_common():

            sheet.append(
                [
                    word,
                    count,
                ]
            )



def export_excel(
    workbook,
    path,
):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    workbook.save(
        path
    )