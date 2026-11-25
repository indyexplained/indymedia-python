import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.paths import DATA_DIR, EXCEL_DIR, HTML_DIR, IMAGE_DIR, PROJECT_ROOT
