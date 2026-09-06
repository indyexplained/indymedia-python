import re
from pathlib import Path
from datetime import datetime
from collections import Counter
from path_config import DATA_DIR
import sys

from bs4 import BeautifulSoup

from filters import WORD_WHITELIST


sys.stdout.reconfigure(encoding="utf-8") # type: ignore

USE_WHITELIST = True


DATE_PATTERN = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    r"\.\s\d{2},\s\d{4}"
)


EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@"
    r"[A-Za-z0-9.-]+\."
    r"[A-Za-z]{2,}\b"
)


PATTERNS = {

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



def extract_title(
    soup: BeautifulSoup
):

    if soup.title:
        return soup.title.text.strip()

    return ""



def extract_content(
    soup: BeautifulSoup
):

    content = soup.find(
        "div",
        class_="content"
    )

    if not content:
        return ""


    return content.get_text(
    "\n",
    strip=True
    )      



def remove_emails(text):

    return EMAIL_PATTERN.sub(
        "",
        text
    )



def extract_date(text):

    match = DATE_PATTERN.search(
        text
    )

    if match:
        return match.group(0)

    return None



def format_date(date):

    if not date:
        return None

    return datetime.strptime(
        date,
        "%b. %d, %Y"
    )



def extract_matches(
    category,
    text,
    pattern
):

    matches = pattern.findall(
        text
    )


    matches = [
        x.lower()
        for x in matches
    ]


    if USE_WHITELIST:

        whitelist = {
            x.lower()
            for x in WORD_WHITELIST.get(
                category,
                []
            )
        }


        matches = [
            x
            for x in matches
            if x in whitelist
        ]


    return matches



def analyze_text(text):

    results = {}


    for category, pattern in PATTERNS.items():

        matches = extract_matches(
            category,
            text,
            pattern,
        )


        results[category] = {
            "matches": matches,
            "count": Counter(matches),
        }
    return results



def parse_article(
    file_path: Path
):

    html = file_path.read_text(
        encoding="utf-8"
    )


    soup = BeautifulSoup(
        html,
        "lxml"
    )


    content = remove_emails(
        extract_content(soup)
    )


    raw_date = extract_date(
        content
    )


    return {

        "file": file_path,

        "title": extract_title(
            soup
        ),

        "content": content,

        "raw_date": raw_date,

        "date": format_date(
            raw_date
        ),

        "matches": analyze_text(
            content
        ),

    }

if __name__ == "__main__":
    ARTICLE_TEST = DATA_DIR / "html/Trabajadora_es/2002_04_20066.html"
    parse_article(ARTICLE_TEST)