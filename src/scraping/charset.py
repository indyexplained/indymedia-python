import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import asyncio
import re


from src.paths import HTML_DIR

CONCURRENT_FILES: int = 30


def decode_html(raw: bytes) -> tuple[str, str]:
    """
    Try likely encodings used by the archive.
    Returns (text, detected_encoding).
    """

    encodings = [
        "utf-8",
        "cp1252",
        "iso-8859-1",
    ]

    for encoding in encodings:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            pass

    raise UnicodeDecodeError(
        "unknown",
        raw,
        0,
        len(raw),
        "Could not determine encoding",
    )


def update_charset_meta(html: str) -> str:
    """
    Change charset declarations to UTF-8.
    """

    # <meta charset="ISO-8859-1">
    html = re.sub(
        r'(<meta\s+[^>]*charset\s*=\s*["\']?)[^"\'>\s]+',
        r'\1UTF-8',
        html,
        flags=re.IGNORECASE,
    )

    # charset=ISO-8859-1 inside Content-Type declarations
    html = re.sub(
        r'(charset\s*=\s*)[^;"\'\s>]+',
        r'\1UTF-8',
        html,
        flags=re.IGNORECASE,
    )

    return html


def convert_file(file_path: Path) -> str:

    raw = file_path.read_bytes()

    html, encoding = decode_html(raw)

    html = update_charset_meta(html)

    file_path.write_text(
        html,
        encoding="utf-8",
    )

    return encoding


async def convert_worker(
    file_path: Path,
    semaphore: asyncio.Semaphore,
) -> bool:

    async with semaphore:

        try:

            encoding = await asyncio.to_thread(
                convert_file,
                file_path,
            )

            print(
                f"Converted [{encoding} -> utf-8]: "
                f"{file_path}"
            )

            return True

        except Exception as error:

            print(
                f"FAILED {file_path}: {error}"
            )

            return False


async def main() -> None:

    html_files = list(
        HTML_DIR.rglob("*.html")
    )

    print(
        f"Found {len(html_files)} HTML files"
    )

    semaphore = asyncio.Semaphore(
        CONCURRENT_FILES
    )

    tasks = [
        convert_worker(
            file_path,
            semaphore,
        )
        for file_path in html_files
    ]

    results = await asyncio.gather(
        *tasks
    )

    successful = sum(results)
    failed = len(results) - successful

    print()
    print("Finished")
    print(f"Converted: {successful}")
    print(f"Failed: {failed}")


if __name__ == "__main__":
    asyncio.run(main())