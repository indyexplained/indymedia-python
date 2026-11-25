import subprocess
import sys
from pathlib import Path

from src.paths import PROJECT_ROOT

# Enable stages 
RUN_SCRAPE: bool = False
RUN_DOWNLOAD: bool = False
RUN_IMAGE_ANALYZE: bool = True
RUN_ANALYZE: bool = False

# Discovery prints page counts for src/scraping/indymedia_archive.py.
RUN_DISCOVER: bool = False
# ZIPs are written under data/zips
RUN_ZIP: bool = False

SCRAPING_DIR: Path = PROJECT_ROOT / "src" / "scraping"
ANALYSIS_DIR: Path = PROJECT_ROOT / "src" / "analysis"


def run_script(script_path: Path) -> None:
    print(f"Running: {script_path.name}")
    try:
        result = subprocess.run([sys.executable, str(script_path)], cwd=PROJECT_ROOT)
        result.check_returncode()
        print(f"[{script_path.name} finished successfully]\n")
    except subprocess.CalledProcessError as e:
        print(f"\n[Error running {script_path.name} (exit code: {e.returncode})]")
        sys.exit(e.returncode)
    except KeyboardInterrupt:
        print(f"\n[Interrupted {script_path.name}]")
        sys.exit(1)

def main() -> None:
    print("Starting Indymedia Xplained Pipeline...\n")
    
    if RUN_DISCOVER:
        run_script(SCRAPING_DIR / "discoverer.py")
        
    if RUN_SCRAPE:
        run_script(SCRAPING_DIR / "scrape_urls.py")
        
    if RUN_DOWNLOAD:
        run_script(SCRAPING_DIR / "article_downloader.py")

    if RUN_IMAGE_ANALYZE:
        run_script(ANALYSIS_DIR / "analyze_images.py")
        
    if RUN_ZIP:
        run_script(SCRAPING_DIR / "zipper.py")
        
    if RUN_ANALYZE:
        run_script(ANALYSIS_DIR / "analyze_articles.py")
        
    if not any([RUN_DISCOVER, RUN_SCRAPE, RUN_DOWNLOAD, RUN_IMAGE_ANALYZE, RUN_ZIP, RUN_ANALYZE]):
        print("No steps were enabled")

if __name__ == "__main__":
    main()
