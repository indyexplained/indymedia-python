import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime

from bs4 import BeautifulSoup, Tag

from src.analysis.filters import WORD_WHITELIST
from src.analysis.models import Article, ArticlePart, LanguageCategory, RawPart, WordMatches
from src.paths import DATA_DIR


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

USE_WHITELIST: bool = True

DATE_PATTERN: re.Pattern[str] = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    r"\.\s\d{1,2},\s\d{4}"
)
EMAIL_PATTERN: re.Pattern[str] = re.compile(
    r"\b[A-Za-z0-9._%+-]+@"
    r"[A-Za-z0-9.-]+\."
    r"[A-Za-z]{2,}\b"
)
PATTERNS: dict[LanguageCategory, re.Pattern[str]] = {
    "X": re.compile(
        r"\b[a-záéíóúñ]+x(?:s)?\b",
        re.IGNORECASE,
    ),
    "AT": re.compile(
        r"(?<![A-Za-z0-9._%+-])"
        r"[a-záéíóúñ]+@(?:s)?"
        r"(?![A-Za-z0-9._%+-])",
        re.IGNORECASE,
    ),
}
EXCLUDED_BODY_CLASSES: set[str] = {"media", "link"}


def extract_title(soup: BeautifulSoup) -> str:
    heading = soup.find("p", class_="heading")
    if heading:
        title = heading.find("strong", class_="heading")
        if title:
            return title.get_text(" ", strip=True)

    if soup.title:
        return soup.title.get_text(" ", strip=True)
    return ""


def remove_emails(text: str) -> str:
    return EMAIL_PATTERN.sub("", text)


def extract_date(text: str) -> str | None:
    match = DATE_PATTERN.search(text)
    if match:
        return match.group(0)
    return None


def format_date(date: str | None) -> datetime | None:
    if not date:
        return None
    return datetime.strptime(date, "%b. %d, %Y")


def extract_matches(category: LanguageCategory, text: str, pattern: re.Pattern[str]) -> list[str]:
    matches = [match.lower() for match in pattern.findall(text)]

    if USE_WHITELIST:
        whitelist = {
            word.lower()
            for word in WORD_WHITELIST.get(category, set())
        }
        matches = [
            match
            for match in matches
            if match in whitelist
        ]
    return matches


def analyze_text(text: str) -> dict[LanguageCategory, WordMatches]:
    results: dict[LanguageCategory, WordMatches] = {}
    for category, pattern in PATTERNS.items():
        matches = extract_matches(category, text, pattern)
        results[category] = {
            "matches": matches,
            "count": Counter(matches),
        }
    return results


def extract_heading_title(heading: Tag) -> str:
    title = heading.find("strong", class_="heading")
    if title:
        return title.get_text(" ", strip=True)
    return ""


def extract_user(heading: Tag) -> str:
    for value in heading.stripped_strings:
        value = value.strip()
        match = re.match(r"(?i)^por\s+(.+?)\s+-\s*$", value)
        if match:
            return match.group(1).strip()
    return ""


def extract_heading_date(heading: Tag) -> str | None:
    date_element = heading.find("em")
    date_text = (
        date_element.get_text(" ", strip=True)
        if date_element
        else heading.get_text(" ", strip=True)
    )
    return extract_date(date_text)


def extract_part_content(body_nodes: Iterable[Tag]) -> str:
    text_parts: list[str] = []
    for node in body_nodes:
        classes = set(node.get_attribute_list("class"))
        if classes.intersection(EXCLUDED_BODY_CLASSES):
            continue

        text = node.get_text("\n", strip=True)
        if text:
            text_parts.append(text)
    return remove_emails("\n".join(text_parts))


def split_content_parts(soup: BeautifulSoup) -> list[ArticlePart]:
    content = soup.find("div", class_="content")
    if not content:
        return [] 

    raw_parts: list[RawPart] = []
    current_part: RawPart | None = None

    for node in content.children:
        if not isinstance(node, Tag):
            continue

        classes = set(node.get_attribute_list("class"))
        if node.name == "p" and "heading" in classes:
            if current_part is not None:
                raw_parts.append(current_part)
            current_part = {"heading": node, "body_nodes": []}
            continue

        if current_part is None:
            continue

        if node.name == "p" and "addcomment" in classes:
            raw_parts.append(current_part)
            current_part = None
            continue

        current_part["body_nodes"].append(node)

    if current_part is not None:
        raw_parts.append(current_part)

    parts: list[ArticlePart] = []
    for index, raw_part in enumerate(raw_parts):
        heading = raw_part["heading"]
        raw_date = extract_heading_date(heading)
        content_text = extract_part_content(raw_part["body_nodes"])
        parts.append(
            {
                "title": extract_heading_title(heading),
                "content": content_text,
                "content_type": (
                    "main article" if index == 0 else "comment"
                ),
                "user": extract_user(heading),
                "raw_date": raw_date,
                "date": format_date(raw_date),
                "matches": analyze_text(content_text),
            }
        )
    return parts


def parse_article(file_path: Path) -> Article:
    html = file_path.read_text(encoding="utf-8")
    soup = BeautifulSoup(html, "lxml")
    parts = split_content_parts(soup)
    title = (
        parts[0]["title"]
        if parts and parts[0]["title"]
        else extract_title(soup)
    )
    return {
        "file": file_path,
        "title": title,
        "parts": parts,
    }


if __name__ == "__main__":
    ARTICLE_TEST: Path = (
        DATA_DIR
        / "html"
        / "Trabajadora_es"
        / "2002_04_20066.html"
    )
    parse_article(ARTICLE_TEST)
