import subprocess
import sys
from pathlib import Path



# Configuration Toggles
# Set to True to run the respective step

# Main

# Runs the url scraper (scrape_urls.py), goes through all pages in archive, extracts hyperlinks, 
# and puts their url in a csv file in data/url_csvs/


RUN_SCRAPE   = False

# Runs the article downloader (article_downloader.py) that gets the articles from the urls
# and puts their html files in data/html/


# Do note this step takes a lot of time and storage
RUN_DOWNLOAD = False

# Runs the analyzer (analyze_articles.py) that analyzes the articles for gendered language and creates
# the excel file, this process is CPU bound, meaning the better your computer, the faster it will run.
RUN_ANALYZE  = True


# Additional

# Runs the discoverer (discoverer.py) that discovers how many pages exist per category and prints them out
# the result should be pasted as a dictionary for CATEGORY_CONFIG in src/scraping/indymedia_archive.py 

RUN_DISCOVER = False

# Runs the zipper (zipper.py) that zips the downloaded html files in data/html into


# zip files in data/html_zip, this is useful for saving space.
RUN_ZIP      = False




# Paths to the scripts
PROJECT_ROOT = Path(__file__).resolve().parent
SCRAPING_DIR = PROJECT_ROOT / "src" / "scraping"
ANALYSIS_DIR = PROJECT_ROOT / "src" / "analysis"




def run_script(script_path):



    print(f"Running: {script_path.name}")
    try:
        # Use the same python executable that is running main.py
        result = subprocess.run([sys.executable, str(script_path)], cwd=PROJECT_ROOT)
        result.check_returncode()
        print(f"[{script_path.name} finished successfully]\n")
    except subprocess.CalledProcessError as e:
        print(f"\n[Error running {script_path.name} (exit code: {e.returncode})]")
        sys.exit(e.returncode)
    except KeyboardInterrupt:
        print(f"\n[Interrupted {script_path.name}]")
        sys.exit(1)

def main():
    print("Starting Indymedia Xplained Pipeline...\n")
    
    if RUN_DISCOVER:
        run_script(SCRAPING_DIR / "discoverer.py")
        
    if RUN_SCRAPE:
        run_script(SCRAPING_DIR / "scrape_urls.py")
        
    if RUN_DOWNLOAD:
        run_script(SCRAPING_DIR / "article_downloader.py")
        
    if RUN_ZIP:
        run_script(SCRAPING_DIR / "zipper.py")
        
    if RUN_ANALYZE:
        run_script(ANALYSIS_DIR / "analyze_articles.py")
        
    if not any([RUN_DISCOVER, RUN_SCRAPE, RUN_DOWNLOAD, RUN_ZIP, RUN_ANALYZE]):


        print("No steps were enabled")

if __name__ == "__main__":
    main()
