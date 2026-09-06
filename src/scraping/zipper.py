import zipfile
from pathlib import Path


from indymedia_archive import CATEGORY_CONFIG
from path_config import HTML_DIR, DATA_DIR



# Config

START_DATE = "2002-01"
END_DATE = "2018-12"

ZIP_DIR = DATA_DIR / "zips"

ZIP_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# Helpers

def sanitize_name(name: str) -> str:

    return (
        name
        .replace("/", "_")
        .replace(" ", "_")
    )


def parse_filename(filename: str):

    """
    Expected:
        YYYY_MM_ID.html

    Returns:
        YYYY-MM
    """

    try:

        parts = filename.stem.split("_") # type: ignore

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
):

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
                file # type: ignore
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


def main():


    for config in CATEGORY_CONFIG.values():

        zip_category(
            config["name"]
        )



if __name__ == "__main__":

    main()