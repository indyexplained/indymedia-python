from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
URL_CSV_DIR = DATA_DIR / "url_csvs"
HTML_DIR = DATA_DIR / "html"