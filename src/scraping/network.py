import sys
from pathlib import Path

if __name__ in ("__main__", "__mp_main__") and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import aiohttp
import asyncio

from src.scraping.charset import decode_html


# Config
CONNECTION_LIMIT: int = 20
CONNECTION_LIMIT_PER_HOST: int = 20
DNS_CACHE_TTL: int = 300


TIMEOUT_TOTAL: int = 60
TIMEOUT_CONNECT: int = 30
TIMEOUT_READ: int = 30

MAX_RETRIES: int = 5
RETRY_DELAY: float = 1.5
RETRY_BACKOFF: float = 1.5

RETRYABLE_STATUS_CODES: set[int] = {
    429,
    500,
    502,
    503,
    504,
}


# Act like a browser
HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/138.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

ClientSession = aiohttp.ClientSession

def make_session(
    connection_limit: int=CONNECTION_LIMIT,
    connection_limit_per_host: int=CONNECTION_LIMIT_PER_HOST,
) -> ClientSession:
    connector = aiohttp.TCPConnector(
        limit=connection_limit,
        limit_per_host=connection_limit_per_host,
        ttl_dns_cache=DNS_CACHE_TTL,
    )

    timeout = aiohttp.ClientTimeout(
        total=TIMEOUT_TOTAL,
        connect=TIMEOUT_CONNECT,
        sock_read=TIMEOUT_READ,
    )

    session = aiohttp.ClientSession(
        connector=connector,
        timeout=timeout,
        headers=HEADERS,
    )

    return session

async def fetch_bytes_from_url(
    session: ClientSession,
    url: str,
) -> bytes:
    last_error: Exception | None = None
    delay = RETRY_DELAY

    for attempt in range(MAX_RETRIES):
        try:
            async with session.get(url) as resp:
                resp.raise_for_status()
                return await resp.read()
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            last_error = error
            if (
                isinstance(error, aiohttp.ClientResponseError)
                and error.status not in RETRYABLE_STATUS_CODES
            ):
                break
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(delay)
                delay *= RETRY_BACKOFF

    raise RuntimeError(f"Failed to fetch {url}") from last_error


async def fetch_html_from_url(
    session: ClientSession,
    url: str,
) -> str:
    """Fetch HTML with the retry and character decoding shared by the scrapers."""
    raw = await fetch_bytes_from_url(session, url)
    html, _encoding = decode_html(raw)
    return html



async def debug_request() -> None:
    async with make_session() as session:
        html = await fetch_html_from_url(session, TARGET_URL)
        print(html[:100])

TARGET_URL: str = "https://argentina.indymedia.org/news/2005/03/275355.php"


if __name__ == "__main__":
    asyncio.run(debug_request())
