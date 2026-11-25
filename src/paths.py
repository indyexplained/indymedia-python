from pathlib import Path


PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = PROJECT_ROOT / "data"
URL_CSV_DIR: Path = DATA_DIR / "url_csvs"
HTML_DIR: Path = DATA_DIR / "html"
EXCEL_DIR: Path = DATA_DIR / "excel_files"
IMAGE_DIR: Path = DATA_DIR / "images"


def sanitize_category(name: str) -> str:
    return name.replace("/", "_").replace(" ", "_")
