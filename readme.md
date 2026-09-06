# Indymedia-Argentina-Project

This script uses Python 3.14.3 to run

## Preface

As a part of the[ Indymedia Xplained](https://indymediaxplained.com/) initiative, researchers are trying to analyze archived Indymedia Argentina articles and comments. 

In an attempt to retrieve urls, we first used the Wayback Machine's Capture inDeX to collect metadata about the Indymedia Argentina's archived data, in which we found that proper articles follow a url format:

`https://argentina.indymedia.org/news/YYYY\MM/ID.php`

While the Wayback Machine provided in a list of urls we could use, the list was incomplete and had no categorical organization. Instead, we opted for use of Indymedia Argentina's own archives.

However, we found the archivo.argentina.indymedia.org user interface to be a bit misleading. Archival datasets were organized oddly and incomplete. With some digging, we determined that archives found in the https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php webpages were the most useful.

However, these webpages only offered summaries of articles and links to them, not the articles themselves. We did not deem it a sufficient enough corpus for the purposes of our investigagtion. Each summary is accompanied by a hyperlink in the `YYYY/MM/ID.php` format. As a result, we needed a scraper that could go through all the webpages in the summary archives and extract all the real article urls. This way, we get a complete and organized list of links to begin our research with.

This script's purpose is to collect all urls of archived articles located in archivo.argentina.indymedia.org for later use in word analysis reasearch.

## Libraries

The libraries used in this script are **Requests**, **BeautifulSoup**, **Re**, **CSV**, **urllib**, and **urllib3**

This script requires the download of the **Requests**, **BeautifulSoup**, **urllib3** libraries if not done so already. To install them, run this command in your terminal:

```bash
pip install requests bs4 urllib3
```

### Requests
The Requests library allows the script to make http requests to the internet. In particular, it allows us to request html from urls like www.archivo.argentina.indymedia.org to scrape them.

### BeautifulSoup
The BeautifulSoup library allows for easy parsing of scraped html. In this script, it is used to extract urls from html.

### Re (Regular Expression)
The Re import allows the script to filter strings (text) to fit specific patterns. In this script it used to filter links extracted from the articles.

### CSV (Comma-Seperated Values)
The CSV import allows for the writing of .CSV files. These files allow for plain-text to be organized by headers.

### urllib & urllib3
Both libraries are used to parse urls and request html with the Requests library.


## Config.py

Config.py defines rules for url scraping. It defines the function `make_session()` to allow it to request information from the internet using the Requests library. This session allows the script to request html multiple times with safeguards in place.

### Imports 

This script requires **Requests** and **urllib3** 
```python
from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
```

### Session Parameters
Under `make_session()` function:

```python
  session = Session()

  session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,*/*;q=0.8"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        }
    )
```
Defines the parameters for the session. This session in particular will act like a browser, accept raw html, and stay alive for as long as the script needs it.

### Retry Method

```python
retry = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1.5,
        status_forcelist=[
            429,
            500,
            502,
            503,
            504,
        ],
        allowed_methods={"GET"},
        raise_on_status=False,
    )

    adapter = HTTPAdapter(
        max_retries=retry,
        pool_connections=20,
        pool_maxsize=20,
    )

    session.mount("http://", adapter)
    session.mount("https://", adapter)
```

This defines the parameters for retrying html requests. Mass HTTP requests failures may happen frequently, so a retry method ensures resilience. This particular code has been written to retry failed requests 5 times and to reject certain error codes. 

## scrape_urls.py
This is the main script that extracts all urls from a requested site, in this case, www.archivo.argentina.indymedia.org
All urls are stored in a CSV file by the category it was first featured on.

the script will:
1. Create a session using `config.py`
2. Create a CSV file for a category of webpages
3. Use that session to request the html from a webpage from https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php
5. Use BeautifulSoup to extract all possible urls from said webpage
6. Filter and normalize urls, only allowing a specific format of urls and deduplicating any repeated urls. 
7. Write said urls to the CSV file
8. Check if a webpage is empty, if so it marks the category as done and moves on to scraping the next category of pages.

The rest of this section will outline processes in more detail.

### Imports

This script requires **Requests**, **BeautifulSoup**, **Re**, **PathLib**, **CSV**, and **urllib**. In addition, it imports `make_session()` from `config.py`
```python
from requests import Session
from config import make_session
from bs4 import BeautifulSoup
import re
from pathlib import Path
import csv
from urllib.parse import urlparse, urlunparse
```

### URL Matching
```python
ARTICLE_URL_PATTERN = re.compile(
    r"https?://argentina\.indymedia\.org/news/\d{4}/\d{2}/\d+\.php"
)

MIRROR_ARTICLE_URL_PATTERN = re.compile(
    r"https?://argentina\.linefeed\.org/news/\d{4}/\d{2}/\d+\.php"
)
```
Defines the pattern for urls the script will look for using **Regular Expression**. This can be understood as:

Look for urls starting `argentina.indymedia.org/news` followed by a date in a `/YYYY/MM/` format, finally ending with an id and a `.php` 

In our findings, we found Indymedia Argentina also had a mirror site (taken down) in the form of www.argentina.linefeed.org which were sometimes used interchangebly in the main site. So it is defined here as well as a pattern to look for.

### Misc Configurations


```python
ARCHIVE_URL_TEMPLATE = (
    "https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php"
    "?category_id={category_id}&page={page}"
)
```
Defines the url format for archive webpages. Taking in a category id and a page number.



```python
START_PAGE = 1
```
Defines at what page to start scraping a category. Setting it to `2` for example would start scraping at page 2 using the archive url template. Best used for debugging. All categories have an unspecified amount of webpages.


```python
CATEGORY_IDS = {
    17: "Nacionales",
    18: "Internacionales",
    19: "Trabajadora/es",
    #...
}
```
The dictionary lists the all category ids and their respective name as found in the indymedia argentina archives. Some category ids are inactive. To disable a category from being scraped it can be commented out using the pound symbol.

### Webpage to List of URLs

This section will outline functions that go from a webpage url to the complete list of urls found within it.

```python
def fetch_html_from_url(session: Session, url: str, timeout: int = 30) -> str:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text
```
`fetch_html_from_url(session, url, timeout)` takes in a url, in this case in the format of a `ARCHIVE_URL_TEMPLATE`, as well as a Session from `make_session()`, and an optional timeout (default is 30 seconds).

It returns raw HTML to be used by later functions or flags an error in the request. 


```python
def extract_urls(html: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")

    urls = []

    for tag in soup.find_all("a", href=True):
        href = tag.get("href")

        if not isinstance(href, str):
            continue

        href = href.strip()

        if href:
            urls.append(href)

    return urls
```
`extract_urls(html)` takes in raw HTML and returns a list of all hyperlinked urls in it with the BeautifulSoup library. 

Using BeautifulSoup, it searches through all references of the `<a>` tag with a `href` attribute, which denotes a hyperlink in the HTML. For each hyperlink, it strips the url and adds it to our table of all collected urls.


```python
def filter_urls(urls: list[str], patterns: list[re.Pattern[str]]) -> list[str]:
    matches = []

    for url in urls:
        for pattern in patterns:
            if pattern.fullmatch(url):
                matches.append(url)
                break

    return matches
```

`filter_urls(urls, patterns)` takens in a list of urls from `extract_urls()` and a list of Regular Expressions (Regex: words prompted into the search), returning a filtered list of urls that match the Regex. In this script, it filters for urls that fit the main and the mirror Indymedia Argentina sites.


```python
def clean_urls(urls: list[str]) -> list[str]:
    cleaned_urls = []
    for url in urls:
        url = url.strip()
        url = url.replace('"', "")
        url = url.replace("'", "")
        url = url.replace("\u0093", "")
        url = url.replace("\u0094", "")
        cleaned_urls.append(url)

    return cleaned_urls
   ```
   `clean_urls(urls)` takes a list of urls from `filtered_urls()` and returns a new list with urls without invalid characters or quotation marks.

   ```python
   def normalize_urls(urls: list[str], main_url_pattern: re.Pattern[str], mirror_url_patterns: list[re.Pattern[str]]) -> list[str]:
    normalized = []
    for url in urls:
        parsed = urlparse(url)

        netloc = parsed.netloc.lower()

        if netloc.startswith("www."):
            netloc = netloc[4:]

        if netloc != main_url_pattern.pattern.split("/")[2]:
            for mirror_url_pattern in mirror_url_patterns:
                if mirror_url_pattern.fullmatch(url):
                    netloc = main_url_pattern.pattern.split("/")[2]
                    break

        if netloc.endswith(":80"):
            netloc = netloc[:-3]
        elif netloc.endswith(":443"):
            netloc = netloc[:-4]

        normalized.append(urlunparse((
            "http",
            netloc,
            parsed.path.rstrip("/"),
            "",
            "",
            "",
        )))

    return normalized
   ```
`normalize_urls(urls, main_url_pattern, mirror_url_patterns)` then takes the list of urls from `clean_urls()` and normalizse each link; its will also createa list of possible mirror url patterns. For each url, it will make all characters lowercase, remove the `www.`, turn any mirror domains (`mirror_url_patterns`) into the main domain (`main_url_pattern`), and get rid of legacy `:80` and `:443` ports. This makes all urls identical. 

We found that the mirror domain site format worked identical to the main domain site. In this case, replacing the mirror domain with the main domain worked.

```python
seen_urls = set()

def deduplicate_urls(urls: list[str]) -> list[str]:
    deduplicated_urls = []
    for url in urls:
        if url not in seen_urls:
            seen_urls.add(url)
            deduplicated_urls.append(url)

    return deduplicated_urls
```
`deduplicate_urls(urls)` takes in a list of urls from `normalize_urls`. It tracks them using the set `seen_urls` and returns a list of urls that haven't already been saved. This ensures that urls aren't repeated in our list.

```python
def create_csv(path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["url", "page"])

def write_urls_to_csv(article_urls: list[str], page_number: int, category_name: str) -> None:
    safe_category_name = category_name.replace("/", "_").replace(" ", "_")

    with open(f"urls_{safe_category_name}.csv", "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for url in article_urls:
            writer.writerow([url, page_number])
```
Both functions pertain to the output file. `create_csv(path)` takes in a requested path (a command that sends information to an alocated place) for a CSV file (a simple spreadsheet) and creates it with the headers `url` and `page`. `write_urls_to_csv(article_urls, page_number, category_name)`. It takes in a list of urls from `deduplicate_urls()`, the page number for which the links where extracted from, and the name of the category for which it was found. It writes the information found from each url into its appropiate category.

### Main Loop
This section outlines how the previous pipeline (commands) fits within a loop (will repeat)

```python
def is_archive_page_empty(html: str) -> bool:
    soup = BeautifulSoup(html, "lxml")

    content = soup.find("div", class_="content")
    if not content:
        return True

    titles = content.select("h3.titulo a")
    blurbs = content.find_all("div", class_="blurb")
    tables = content.find_all("table")

    return not (titles or blurbs or tables)
  ```
`is_archive_page(html)` checks whether a page is empty in the archive and takes in html from `fetch_html_from_url`. It checks the html using BeautifulSoup for the `content` attribute, which we found contains the articles/information of the archived page. We focused on the 'content' attribute, as empty sites existed as an empty user interface. We also noticed that pages with actual content usually had titles, 'blurbs', or tables, so if a page does not contain any of those aforementioned tags, it was marked as empty.

This function is used to find where a category has ended and stops the script from trying to extract links from it. It does so once the script has hit8 an empty page.

```python
def scrape_category(session: Session, category_id: int, category_name: str) -> None:

    page_number = START_PAGE #[1]
    
    safe_category_name = category_name.replace("/", "_").replace(" ", "_")
    create_csv(f"urls_{safe_category_name}.csv") #[2]

    while True: #[3]
        url = ARCHIVE_URL_TEMPLATE.format(category_id=category_id, page=page_number) #[4]

        try: #[5]
            html = fetch_html_from_url(session, url) #[6]

        except Exception as e: 
            print(f"Error fetching page {page_number} for category {category_name}: {e}")
            page_number += 1
            continue

        if is_archive_page_empty(html): #[7]
            print(f"Page {page_number} is empty.")
            print(f"Finished scraping category {category_name}.")
            break
        #[8]
        urls = extract_urls(html)
        filtered_urls = filter_urls(
            urls,
            [ARTICLE_URL_PATTERN, MIRROR_ARTICLE_URL_PATTERN]
        )
        cleaned_urls = clean_urls(filtered_urls)
        normalized_urls = normalize_urls(cleaned_urls, ARTICLE_URL_PATTERN, [MIRROR_ARTICLE_URL_PATTERN])
        deduplicated_urls = deduplicate_urls(normalized_urls)

        write_urls_to_csv(deduplicated_urls, page_number, category_name)
        print(f"Scraped page {page_number} for category {category_name}.")
        
        page_number += 1 #[9]
```
This function takes in a session from `make_session()`, a category id, and its respective name.

In order, the function:
1. Sets up a page number (`page_number`) to start from as declared in `START_PAGE`.
2. Take the category name, turn into an acceptable file name, and create a CSV file for it.
3. Start a loop (running through the code outlined above) for every page.
4. Format the webpage url with the `page_number` and the category `category_id`.
5. Set up an error handler incase step 6 fails; that being the command to print out a warning message and go on to the next page.
6. Attempt to get the html using `fetch_html_from_url()`.
7. Check if the current page is empty with `is_page_empty()`, if so, break the loop from step 3 and stop scraping the category
8. Assuming useful webpage html, go through the process outlined in **Webpage to List of URLs**
9. Add to `page_number` so the loop in step 3 goes on to the next page.


```python
def main():
    session = make_session()

    for category_id, category_name in CATEGORY_IDS.items():
        
        scrape_category(session, category_id, category_name)

    session.close()
    
```
This function outlines the basic loop of the script. It will make the session begin scraper functions. Then for every category in `CATEGORY_IDS` it will scrape it using `scrape_category`. The end result is CSV files per category with scraped urls.
