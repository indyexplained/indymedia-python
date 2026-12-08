# Indymedia Xpl@ined

*Tracing the Gender-Neutral X in Argentina*

Indymedia Xpl@ined is an ongoing digital humanities project on the history of gender-neutral language in Argentina. We use the archives of **Indymedia Argentina (2002–2018)** to trace how the “@”, “x”, “e”, and “i” emerged, circulated, and were debated as alternatives to gendered forms in Spanish.

We situate the “x” within the history of Argentina’s social movements and the digital activism of the early twenty-first century. Our research follows debates that grew out of the political work of labor and shantytown activists, feminists, and sexual dissidents. The shift from the “@” to the “x” brings together two concerns. Activists had to navigate a medium in which the “@” was already familiar from email addresses. They were also looking for ways to challenge the universal masculine in Spanish.

The website brings together historical analysis, visualizations, and primary sources. This repository contains the scripts we use to collect and examine those sources. [Indymedia Xplained research website](https://indymediaxplained.com/).

## How the archive works

The archive groups links into dated listings. Some categories refer to regions, such as Alto Valle. Others refer to topics, such as Género. Each category can have several pages of links. An article can appear in more than one category. The article page brings together the original post and any comments that follow it.

```mermaid
flowchart TD
    accTitle: How readers reach an archive article
    accDescr: Regional and thematic listings can link to the same article page, which contains the original post and any comments.
    archive["Indymedia Argentina archive"] --> region["Regional listing"]
    archive --> topic["Thematic listing"]
    region --> article["Individual article page"]
    topic --> article
    article --> original["Original post and its images"]
    article --> comments["Reader comments, when present"]
```

For example, the first Alto Valle listing uses category ID `44` and page number `1`. Our saved URL list records an article from that listing at `/news/2010/01/716578.php`. The URL tells us the posting month and the article ID. We keep those pieces in the filename `2010_01_716578.html`. The category folder records where we found the link. [Alto Valle listing](https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php?category_id=44&page=1) · [Example article](https://argentina.indymedia.org/news/2010/01/716578.php).

## What we collect and count

- **Article pages.** We collect links from each category and save copies of the pages so we can analyze the same files again.
- **Forms in articles and comments.** The current scripts look for forms ending in `x` or `@`, including plurals. By default, they count candidates on predefined word lists. The broader research also studies the “e” and the “i”. The current workbooks cover the “x” and the “@”.
- **Images in original posts.** We record where each image was used, keep its source URL, and add a preview to the workbook when the saved file supports one.
- **Text in images.** A separate OCR experiment tests how much text can be recovered from cached images. Its results are kept apart from the counts for articles and comments.

## How to read the workbooks

A text workbook covers one archive category and contains two worksheets, **X uses** and **@ uses**. A row represents a matched form in one part of an article page. If a comment contains `todxs` twice, its row shows a count of two and a content type of `comment`. If the original post also uses the form, it contributes its own row. The filename connects these rows to the saved article page. The date, when available, belongs to the post or comment that supplied the text.

The counts reflect the word lists and the pages we were able to collect. A workbook can omit a form that falls outside the lists or a page we could not retrieve. The same article can also contribute rows to several category workbooks. Use one workbook to describe that category. For a total across categories, account for repeated article filenames first.

The image workbooks follow the links from articles to images. If the same image is used in several articles, those uses can still have separate rows. **Same image as row** points to an earlier row in the same workbook when the saved image files have identical contents.

## Run the pipeline

Run the commands from the repository root. This setup uses PowerShell and Python 3.14.3.

```powershell
python --version
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Start from a fresh checkout

The `data/` directory is excluded from Git. These two commands contact the archive and populate it. The first uses the category page counts already in the code. The second downloads articles dated January 2002 through December 2018 under the current settings.

```powershell
.\venv\Scripts\python.exe src/scraping/scrape_urls.py
.\venv\Scripts\python.exe src/scraping/article_downloader.py
```

Look for CSVs in `data/url_csvs/` and category folders in `data/html/`. If a download stops partway through, rerun the downloader. It reuses nonempty files and reports failed URLs in `failed_urls.txt`. Once you have saved articles, use the commands below to turn them into workbooks.

### Work with saved articles

If you already have saved HTML under `data/html/`, start here. The first command writes a workbook with **X uses** and **@ uses** sheets for each selected category. The second reads saved article pages and builds the image workbooks using the files already on disk. It keeps rows for missing images so the references remain visible.

```powershell
.\venv\Scripts\python.exe src/analysis/analyze_articles.py
.\venv\Scripts\python.exe src/analysis/analyze_images.py --offline
```

Omit `--offline` if you want the image stage to fetch missing files. You can also set the Boolean switches in `main.py` and run `.\venv\Scripts\python.exe main.py` to launch several stages in sequence. The current defaults enable image analysis alone, with downloads allowed. [Pipeline entry point](main.py).

## Find the outputs

| Output | Location | What it contains |
| --- | --- | --- |
| URL lists | `data/url_csvs/urls_<category>.csv` | Article URL and first listing page where it was found in that category |
| Article pages | `data/html/<category>/<year>_<month>_<id>.html` | Saved page with the original post and any comments |
| Text workbooks | `data/excel_files/<category>.xlsx` | Counts for the “x” and “@” by article or comment |
| Image workbooks | `data/excel_files/images/<category>.xlsx` | Article links, image links, descriptions when available, and previews when supported |
| Image cache | `data/images/<category>/` | Saved image files used by the workbook and OCR |
| Optional HTML ZIPs | `data/zips/` | Saved articles packaged by category |
| Optional OCR reports | `data/ocr_statistics.json` and `data/ocr_gallery.html` | How the OCR sample performed and which images it examined |

Keep the image workbooks and cache in the same relative locations if you want the workbook links to local images to work. The architecture guide covers category selection, cache behavior, ZIP export, and the OCR setup. [Architecture guide](ARCHITECTURE.md).
