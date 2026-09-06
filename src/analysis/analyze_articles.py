from pathlib import Path
import os

from concurrent.futures import (
    ProcessPoolExecutor,
    as_completed,
)


from path_config import (
    HTML_DIR,
    EXCEL_DIR,
)


from article_parser import (
    parse_article,
    PATTERNS,
)


from excel_export import (
    create_workbook,
    add_article_row,
    update_word_counts,
    write_word_frequency,
    export_excel,
)




# Configuration


OUTPUT_FILE = (
    EXCEL_DIR /
    "gender_neutral_analysis_fixed.xlsx"
)


DEDUPLICATE_ARTICLES = True




# Workers



def parse_worker(job):

    category_name, file_path = job


    article = parse_article(
        file_path
    )


    # Keep original archive location
    article["archive_category"] = (
        category_name
    )


    return article




# Job collection



def collect_jobs():

    jobs = []


    for category_dir in sorted(
        HTML_DIR.iterdir()
    ):

        if not category_dir.is_dir():
            continue


        print(
            f"Queueing {category_dir.name}..."
        )


        for html_file in category_dir.glob(
            "*.html"
        ):

            jobs.append(
                (
                    category_dir.name,
                    html_file,
                )
            )


    return jobs




# Deduplication



def merge_archive_category(
    old,
    new,
):

    categories = set(
        old.split("; ")
    )


    categories.add(
        new
    )


    return "; ".join(
        sorted(categories)
    )



def deduplicate_articles(
    articles,
):

    merged = {}


    for article in articles:

        # filename is unique article ID
        key = article["file"].name


        if key not in merged:

            merged[key] = article


        else:

            merged[key]["archive_category"] = (
                merge_archive_category(
                    merged[key]["archive_category"],
                    article["archive_category"],
                )
            )


    return list(
        merged.values()
    )




# Main



def main():

    jobs = collect_jobs()


    if not jobs:

        print(
            "No HTML files found"
        )

        return



    categories = list(
        PATTERNS.keys()
    )


    (
        workbook,
        article_sheets,
        word_sheets,
        word_counters,
    ) = create_workbook(
        categories
    )



    workers = os.cpu_count() or 4



    print(
        f"\nProcessing {len(jobs)} files "
        f"using {workers} workers\n"
    )



    parsed_articles = []

    processed = 0
    failed = 0



    with ProcessPoolExecutor(
        max_workers=workers
    ) as executor:


        futures = [

            executor.submit(
                parse_worker,
                job,
            )

            for job in jobs

        ]



        for future in as_completed(
            futures
        ):

            try:

                article = future.result()


                parsed_articles.append(
                    article
                )


            except Exception as error:

                failed += 1

                print(
                    "FAILED:",
                    error,
                )



            processed += 1



            if processed % 100 == 0:

                print(
                    f"Parsed "
                    f"{processed}/{len(jobs)} "
                    f"| Failed {failed}"
                )



    print(
        "\nParsing complete"
    )


    print(
        f"Articles loaded: {len(parsed_articles)}"
    )



    if DEDUPLICATE_ARTICLES:

        before = len(
            parsed_articles
        )


        parsed_articles = deduplicate_articles(
            parsed_articles
        )


        after = len(
            parsed_articles
        )


        print(
            f"Deduplicated: {before} -> {after}"
        )



    print(
        "\nWriting Excel..."
    )



    for article in parsed_articles:


        for category in categories:


            if article["matches"][category]["matches"]:


                add_article_row(
                    article_sheets[category],
                    category,
                    article,
                )



        update_word_counts(
            word_counters,
            article,
        )



    write_word_frequency(
        word_sheets,
        word_counters,
    )



    export_excel(
        workbook,
        OUTPUT_FILE,
    )



    print(
        "\nFinished"
    )


    print(
        OUTPUT_FILE
    )


    print(
        f"Failed: {failed}"
    )



if __name__ == "__main__":

    main()