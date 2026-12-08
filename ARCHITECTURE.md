# Architecture

The pipeline passes files from one stage to the next. The archive listing CSVs tell the downloader which pages to fetch. The saved HTML then supplies the text analysis, image analysis, and ZIP stages. OCR reads the image cache as a separate experiment.

```mermaid
flowchart TD
    accTitle: How archive files become research outputs
    accDescr: Listings supply URLs for saved HTML. The HTML supplies text workbooks, image references, and ZIP archives. Downloaded images can supply previews and optional OCR.
    listing["Dated archive listings"] --> csv["URL CSV per category"]
    csv --> html["Saved article HTML"]
    html --> parts["Original post and comments"]
    parts --> text["Text workbooks"]
    html --> refs["Original-post image references"]
    refs --> catalog["Image workbooks"]
    refs --> cache["Image cache"]
    cache --> catalog
    cache --> ocr["Optional OCR"]
    html --> zip["Optional ZIP archives"]
```

Use `main.py` to run enabled stages. It starts with discovery, URL collection, and article download, then runs image analysis, ZIP export, and text analysis. It runs each script with the same Python interpreter and stops if a child process exits with an error. You can also run each script on its own. [Pipeline entry point](main.py).

## From listing to URL list

The listing endpoint lives on `archivo.argentina.indymedia.org`. It takes `category_id` and `page` as query parameters. Article URLs use the form `https://argentina.indymedia.org/news/YYYY/MM/ID.php`. The listing URL tells us where a link was found. The article URL identifies the page we want to save.

| Step | Alto Valle example |
| --- | --- |
| Category configuration | ID `44`, name `Alto Valle` |
| Listing request | `archive_display_by_date.php?category_id=44&page=1` |
| CSV record | `https://argentina.indymedia.org/news/2010/01/716578.php,1` |
| Saved article | `data/html/Alto_Valle/2010_01_716578.html` |

[Alto Valle listing](https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php?category_id=44&page=1) · [Example article](https://argentina.indymedia.org/news/2010/01/716578.php).

`CATEGORY_CONFIG` supplies the list of categories and their page counts. To refresh those counts, run `.\venv\Scripts\python.exe src/scraping/discoverer.py` from the repository root. The script walks pages in order and prints proposed counts. A request failure can end discovery for a category early, so check its output before copying the printed counts into the configuration. [Category configuration](src/scraping/indymedia_archive.py) · [Discovery script](src/scraping/discoverer.py).

The scraper resolves relative links against the listing URL and normalizes recognized archive and Linefeed article links to the main article host. It keeps links that match the article URL pattern and removes query strings and fragments. Within each category it writes one row per URL, with the first page number where the link appeared. It replaces the category CSV after all configured pages were fetched and at least one article URL was found. When a page fails, an existing CSV is kept and the script reports the category as incomplete. [URL scraper](src/scraping/scrape_urls.py).

## From URL list to local HTML

The downloader reads each configured category CSV and filters URLs by the year and month in the article path. The current range is inclusive, from `2002-01` through `2018-12`. It creates one output path per eligible article within a category. The same article can have copies in multiple folders because each folder records its own listing history.

The download workers skip files that already exist and are nonempty. Newly fetched pages are decoded and written as UTF-8. A temporary file is written before the destination is replaced. Failed URLs are appended to `failed_urls.txt`, and the script reports an incomplete run when any configured CSV is missing or any download fails. Successful files stay available for the next run. [Downloader](src/scraping/article_downloader.py) · [HTTP requests and retries](src/scraping/network.py) · [HTML encoding](src/scraping/charset.py) · [Temporary file helper](src/files.py).

To package saved HTML, run `.\venv\Scripts\python.exe src/scraping/zipper.py` from the repository root. The ZIP stage reads those same category folders, applies its own date bounds, and writes archives such as `data/zips/Alto_Valle_2002-01_2018-12.zip`. [ZIP script](src/scraping/zipper.py).

## From HTML to text workbooks

1. **Select the input.** Text analysis reads `*.html` from the selected folders under `data/html/`. By default it selects every category folder. It parses files in parallel and reports individual parse failures.
2. **Read each part.** Inside the archive content block, the parser uses heading elements to find the original post and comments. The first recognized part is the main article. Later parts are comments. It extracts the title, date, and user where available, omits media and link blocks, and removes email addresses from the body text before matching.
3. **Count matches.** The parser looks for candidate forms ending in `x` or `@`, with an optional plural `s`. It lowercases candidates and, by default, keeps only forms on the corresponding word list. It counts each form within the part where it appears.
4. **Merge category membership.** Deduplication groups parsed articles by HTML filename. It keeps one parsed copy and the union of the categories where copies were found. A single article can contribute to each of its category workbooks.
5. **Write the sheets.** Each category workbook has **X uses** and **@ uses** sheets. For each word within a part, the exporter writes its count alongside the article filename, article title, part date, content type, and user. A part with no matches contributes no rows to that sheet.

[Text analysis entry point](src/analysis/analyze_articles.py) · [Article parser](src/analysis/article_parser.py) · [Word lists](src/analysis/filters/) · [Workbook export](src/analysis/excel_export.py).

Deduplication treats copies with the same filename as the same article. If the copies differ, the analysis uses whichever parsed copy it encountered first. The filename also identifies the source page across category workbooks. Category totals overlap, and the workbook schema does not include a separate comment ID.

## From HTML to image workbooks

The image stage reconstructs the article URL from the saved filename. It looks for image tags in the original post and stops at the next heading or the comment boundary. It resolves relative image links against the article URL and records each distinct image URL it found in that post. It takes the description from the image’s alternative text, title, or figure caption, when present.

The stage groups download work by category, article year and month, and image URL. Several workbook rows can refer to the same download. It checks saved files before fetching anything and validates downloaded files before putting them in the cache. In offline mode it checks the cache and leaves local image cells blank when the file is missing. If the scan finds no image references, it exits without producing new workbooks.

Each **Images** worksheet preserves the article and image URLs. It adds relative local links and previews when available. For identical cached files within a workbook, **Same image as row** gives the first row with the same file hash. A hash match means the files have identical bytes. [Image analysis script](src/analysis/analyze_images.py).

## OCR experiment

OCR reads supported files under `data/images/`. It uses a repeatable random sample of up to 1,000 images by default. It first tries the original image and can retry with preprocessing if the first pass yields no text. The statistics file records outcomes, and the gallery links back to the sampled images. Set `SAVE_TEXT = True` to also write extracted text files under `data/image_text/`.

Install Tesseract and its Spanish language data (`spa`). Set `TESSERACT_CMD` to the executable and `TESSDATA_DIR` to the folder that contains the language data. Then run the command from the repository root. [OCR script](src/analysis/extract_image_text.py).

```powershell
.\venv\Scripts\python.exe src/analysis/extract_image_text.py
```

## Settings and run checks

| To change | Setting or location |
| --- | --- |
| Stages run by the entry point | Boolean switches in [main.py](main.py) |
| Archive categories and known page counts | `CATEGORY_CONFIG` in [indymedia_archive.py](src/scraping/indymedia_archive.py) |
| HTML download window or concurrency | `START_DATE`, `END_DATE`, `CONCURRENT_DOWNLOADS` in [article_downloader.py](src/scraping/article_downloader.py) |
| Text categories, columns, or deduplication | `CATEGORIES_TO_ANALYZE`, `OUTPUT_COLUMNS`, `DEDUPLICATE_ARTICLES` in [analyze_articles.py](src/analysis/analyze_articles.py) |
| Text patterns and word-list use | `PATTERNS` and `USE_WHITELIST` in [article_parser.py](src/analysis/article_parser.py) |
| Image categories or size of a trial run | `CATEGORIES_TO_ANALYZE` and `MAX_ARTICLES` in [analyze_images.py](src/analysis/analyze_images.py) |
| ZIP date window | `START_DATE` and `END_DATE` in [zipper.py](src/scraping/zipper.py) |

For a small local check, select one saved category in both analysis scripts. Run text analysis and look for that category’s workbook in `data/excel_files/`. Compare a known match in one saved page with the corresponding sheet, count, and content type. Check the printed parse failure total even if the workbook was written.

Run image analysis with `--offline` for the same category. If there are image references, look for the workbook under `data/excel_files/images/`. Compare a row with the original post and check whether its local link matches a file in the cache. The shared data paths are defined in [paths.py](src/paths.py).
