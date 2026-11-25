"""Independent whole-article keyword search over the saved HTML corpus."""

import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from lxml.etree import ParserError, XMLSyntaxError
from lxml.html import HtmlElement, fromstring
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from src.files import atomic_output
from src.paths import EXCEL_DIR, HTML_DIR, sanitize_category
from src.scraping.indymedia_archive import CATEGORY_CONFIG


KEYWORDS: tuple[str, ...] = (
    "Jujuy",
    "Tupac Amaru",
    "Organización Barrial Tupac Amaru",
    "Milagro Sala",
    "Milagros Sala",
    "Milagros Salas",
    "Milagro Salas",
    "Perro Santillan",
    "Gerardo Morales",
)
OUTPUT_PATH: Path = EXCEL_DIR / "experiments" / "jujuy_keyword_articles.xlsx"
ARTICLE_FILENAME: re.Pattern[str] = re.compile(r"(\d{4})_(\d{2})_(\d+)\.html")
DATE_PATTERN: re.Pattern[str] = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.\s+(\d{1,2}),\s+(\d{4})"
)
MONTHS: dict[str, int] = {
    name: month for month, name in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
    )
}
CATEGORY_NAMES: dict[str, str] = {
    sanitize_category(config["name"]): config["name"]
    for config in CATEGORY_CONFIG.values()
}


@dataclass
class ArticleMatch:
    filename: str
    title: str
    date: datetime | None
    categories: list[str]
    keywords: list[str]
    url: str


@dataclass
class SearchResult:
    articles: list[ArticleMatch] = field(default_factory=list)
    issues: list[tuple[str, str]] = field(default_factory=list)
    article_identities_scanned: int = 0
    copies_scanned: int = 0


def normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return " ".join("".join(char for char in decomposed if not unicodedata.combining(char)).split())


def find_class(element: HtmlElement, tag: str, class_name: str) -> HtmlElement | None:
    selector = f"{tag}[contains(concat(' ', normalize-space(@class), ' '), ' {class_name} ')]"
    nodes: list[HtmlElement] = element.xpath(f"(self::{selector} | .//{selector})[1]")
    return nodes[0] if nodes else None


def search_articles(
    html_dir: Path = HTML_DIR,
    keywords: Sequence[str] = KEYWORDS,
    max_articles: int | None = None,
) -> SearchResult:
    if not html_dir.is_dir():
        raise FileNotFoundError(f"HTML corpus not found: {html_dir}")
    if not keywords or any(not normalize_text(keyword) for keyword in keywords):
        raise ValueError("Supply at least one nonempty keyword")
    if max_articles is not None and max_articles <= 0:
        raise ValueError("max_articles must be positive or None")
    patterns = [
        (keyword, re.compile(r"(?<!\w)" + re.escape(normalize_text(keyword)) + r"(?!\w)"))
        for keyword in dict.fromkeys(keywords)
    ]
    result = SearchResult()
    copies: dict[str, list[Path]] = {}
    for category in sorted(html_dir.iterdir()):
        if category.is_dir():
            for path in category.glob("*.html"):
                if ARTICLE_FILENAME.fullmatch(path.name):
                    copies.setdefault(path.name, []).append(path)
                else:
                    result.issues.append((str(path), "Unrecognized article filename; skipped"))

    identities = sorted(copies)
    if max_articles is not None:
        identities = identities[:max_articles]
    print(f"Searching {len(identities):,} article identities ({len(patterns)} keywords)...", flush=True)
    for filename in identities:
        found: set[str] = set()
        title = ""
        date: datetime | None = None
        for path in copies[filename]:
            result.copies_scanned += 1
            try:
                document = fromstring(path.read_text(encoding="utf-8"))
                content = find_class(document, "div", "content")
                if content is None:
                    result.issues.append((str(path), "No div.content; skipped"))
                    continue
                heading = find_class(content, "p", "heading")
                title_node = find_class(heading, "strong", "heading") if heading is not None else None
                if title_node is None:
                    title_node = document.find(".//title")
                copy_title = " ".join(title_node.itertext()).strip() if title_node is not None else ""
                if not title:
                    title = copy_title
                if date is None and heading is not None:
                    date_node = heading.find(".//em")
                    date_text = " ".join((date_node if date_node is not None else heading).itertext())
                    match = DATE_PATTERN.search(date_text)
                    if match:
                        try:
                            date = datetime(int(match[3]), MONTHS[match[1]], int(match[2]))
                        except ValueError:
                            result.issues.append((str(path), f"Invalid published date: {match[0]}"))
                for node in content.xpath(".//script | .//style | .//noscript"):
                    node.drop_tree()
                text = normalize_text(copy_title + " " + " ".join(content.itertext()))
                found.update(keyword for keyword, pattern in patterns if pattern.search(text))
            except (OSError, UnicodeError, ParserError, XMLSyntaxError, ValueError) as error:
                result.issues.append((str(path), str(error)))

        result.article_identities_scanned += 1
        if found:
            identity = ARTICLE_FILENAME.fullmatch(filename)
            assert identity is not None
            year, month, article_id = identity.groups()
            result.articles.append(ArticleMatch(
                filename=filename, title=title, date=date,
                categories=sorted({CATEGORY_NAMES.get(path.parent.name, path.parent.name) for path in copies[filename]}),
                keywords=[keyword for keyword, _pattern in patterns if keyword in found],
                url=f"https://archivo.argentina.indymedia.org/news/{year}/{month}/{article_id}.php",
            ))
        if result.article_identities_scanned % 1000 == 0:
            print(f"Searched {result.article_identities_scanned:,}/{len(identities):,}; matches: {len(result.articles):,}", flush=True)
    print(f"Matched {len(result.articles):,} articles; {len(result.issues):,} issues", flush=True)
    return result


def export_excel(result: SearchResult, output: Path = OUTPUT_PATH, *, overwrite: bool = False) -> Path:
    if output.exists() and not overwrite:
        raise FileExistsError(f"Output already exists: {output}. Choose another path or set overwrite=True.")
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Articles"
    sheet.append(["Title", "Date", "Categories", "Matched keywords", "Archive URL", "Filename"])
    for article in result.articles:
        sheet.append([
            article.title, article.date, "; ".join(article.categories),
            "; ".join(article.keywords), article.url, article.filename,
        ])
        sheet.cell(sheet.max_row, 1).data_type = "s"
        sheet.cell(sheet.max_row, 2).number_format = "yyyy-mm-dd"
        link = sheet.cell(sheet.max_row, 5)
        link.hyperlink = article.url
        link.style = "Hyperlink"
    for column, width in zip("ABCDEF", (75, 14, 40, 65, 75, 28)):
        sheet.column_dimensions[column].width = width
    if result.issues:
        issues = workbook.create_sheet("Issues")
        issues.append(["Local file", "Issue"])
        for path, message in result.issues:
            issues.append([path, message])
            for cell in issues[issues.max_row]:
                cell.data_type = "s"
        issues.column_dimensions["A"].width = 90
        issues.column_dimensions["B"].width = 75
    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24445C")
        for row in worksheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(output, suffix=".xlsx") as temporary:
        workbook.save(temporary)
    print(f"Saved {len(result.articles):,} articles to {output}")
    return output


if __name__ == "__main__":
    export_excel(search_articles())
