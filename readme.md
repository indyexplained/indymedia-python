# Indymedia Xplained

A local Python 3.14.3 research pipeline for the Indymedia Argentina archive: collect article HTML, count whitelist-based X/@ forms in articles and comments, cache main-article images, and export Excel workbooks. OCR is an independent experiment.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the source map, data contracts, configuration, network policies and known limitations.

## Setup

Run from the repository root:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Use that interpreter below, or activate the environment first. No application package installation is required.

## Run

`python main.py` remains the primary entry point. Edit its Boolean toggles to select stages; they run sequentially in subprocesses and stop on a nonzero child exit. The existing defaults enable only image analysis, which may download missing images.

Individual commands remain available:

```powershell
python src/scraping/discoverer.py
python src/scraping/scrape_urls.py
python src/scraping/article_downloader.py
python src/analysis/analyze_articles.py
python src/analysis/analyze_images.py
python src/analysis/analyze_images.py --offline
python src/scraping/zipper.py
python src/analysis/extract_image_text.py
```

All implementation files live under `src/`. Edit settings directly in these files:

| Settings | Module |
| --- | --- |
| Category names, IDs and page counts | `src/scraping/indymedia_archive.py` |
| HTML date bounds and concurrency | `src/scraping/article_downloader.py` |
| Text category selection, columns and deduplication | `src/analysis/analyze_articles.py` |
| Image selection and concurrency | `src/analysis/analyze_images.py` |
| OCR sampling, Tesseract paths and preprocessing | `src/analysis/extract_image_text.py` |
| ZIP date bounds | `src/scraping/zipper.py` |

OCR requires a separately installed Tesseract executable and Spanish language data. It is not part of `main.py` or inclusive-language counting.

Existing `data/` paths, filenames and cached files are reused. Articles may belong to multiple archive categories. Only X and AT language categories are active; E/I whitelists remain inactive.

## Separate keyword experiment

Open `src/experiments/jujuy_keyword_search.ipynb` in Jupyter or VS Code and run its cells in order. It searches saved articles for the supplied Jujuy, Tupac Amaru, Sala, Santillan, and Morales keywords, ignoring case and accents. Articles and their comments are searched together; each matching article gets one row with title, published date, all archive categories, matched keywords, and a clickable archive URL.

The notebook uses the existing Python requirements; its notebook kernel may additionally need `ipykernel`. Settings allow a partial run or a different output path. The default output is `data/excel_files/experiments/jujuy_keyword_articles.xlsx`; existing workbooks are protected against accidental replacement. The same experiment can run without Jupyter:

```powershell
python src/experiments/jujuy_keyword_search.py
```

This experiment runs independently of `main.py`, makes no network requests, and does not modify the saved HTML.
