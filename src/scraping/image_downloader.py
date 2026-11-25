import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


from src.paths import HTML_DIR
from bs4 import BeautifulSoup



def html_from_path(path : Path) -> str:
    with open(path, "r") as file:
        return file.read()

def get_all_images(html : str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    imgTags = soup.find_all("img")
    return [str(imgTag["src"]) for imgTag in imgTags]


if __name__ == "__main__":
    targetUrl = Path(HTML_DIR / "Trabajadora_es/2002_04_19812.html")
    html = html_from_path(targetUrl)
    print(get_all_images(html))