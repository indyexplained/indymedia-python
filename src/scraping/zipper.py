import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import zipfile


from src.scraping.indymedia_archive import CATEGORY_CONFIG
from src.paths import HTML_DIR, DATA_DIR, sanitize_category



# Config

START_DATE: str = "2002-01"
END_DATE: str = "2018-12"

ZIP_DIR: Path = DATA_DIR / "zips"

ZIP_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# Helpers

sanitize_name = sanitize_category


def parse_filename(filename: Path) -> str | None:

    """
    Expected:
        YYYY_MM_ID.html

    Returns:
        YYYY-MM
    """

    try:

        parts = filename.stem.split("_")

        year = parts[0]
        month = parts[1]

        return f"{year}-{month}"


    except Exception:

        return None



def in_date_range(date: str) -> bool:

    return (
        START_DATE
        <= date
        <= END_DATE
    )




# Zip category

def zip_category(
    category_name: str,
) -> None:

    safe_name = sanitize_name(
        category_name
    )


    source_dir = (
        HTML_DIR /
        safe_name
    )


    if not source_dir.exists():

        print(
            f"Missing directory: {source_dir}"
        )

        return



    zip_path = (
        ZIP_DIR /
        f"{safe_name}_{START_DATE}_{END_DATE}.zip"
    )


    if zip_path.exists():

        zip_path.unlink()



    count = 0


    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:


        for file in source_dir.glob(
            "*.html"
        ):


            article_date = parse_filename(
                file
            )


            if not article_date:

                continue


            if not in_date_range(
                article_date
            ):

                continue



            archive.write(
                file,
                arcname=file.relative_to(
                    source_dir
                ),
            )


            count += 1



    print(
        f"{category_name}: "
        f"{count} files -> {zip_path}"
    )




# Main


def main() -> None:


    for config in CATEGORY_CONFIG.values():

        zip_category(
            config["name"]
        )



if __name__ == "__main__":

    main()