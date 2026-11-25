from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Literal, TypedDict

from bs4 import Tag


type LanguageCategory = Literal["X", "AT"]


class WordMatches(TypedDict):
    matches: list[str]
    count: Counter[str]


class RawPart(TypedDict):
    heading: Tag
    body_nodes: list[Tag]


class ArticlePart(TypedDict):
    title: str
    content: str
    content_type: Literal["main article", "comment"]
    user: str
    raw_date: str | None
    date: datetime | None
    matches: dict[LanguageCategory, WordMatches]


class Article(TypedDict):
    file: Path
    title: str
    parts: list[ArticlePart]


class CategorizedArticle(Article):
    archive_categories: set[str]
