import aiohttp
import asyncio


# Config
CONNECTION_LIMIT = 20 
CONNECTION_LIMIT_PER_HOST = 20
DNS_CACHE_TTL = 300


TIMEOUT_TOTAL = 60
TIMEOUT_CONNECT = 30
TIMEOUT_READ = 30

MAX_RETRIES = 5
RETRY_DELAY = 1.5
RETRY_BACKOFF = 1.5

RETRYABLE_STATUS_CODES = {
    429,
    500,
    502,
    503,
    504,
}


# Act like a browser 
HEADERS = {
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


def make_session() -> aiohttp.ClientSession:
    '''Make an HTTP session'''
    connector = aiohttp.TCPConnector(
        limit=CONNECTION_LIMIT,
        limit_per_host=CONNECTION_LIMIT_PER_HOST,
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


async def fetch_html_from_url(
    session: aiohttp.ClientSession,
    url: str,
) -> str:
    '''Fetch an HTML page'''
    last_error: Exception | None = None
    delay = RETRY_DELAY

    for attempt in range(MAX_RETRIES):
        try:
            async with session.get(url) as resp:

                print(resp.status, url)
                print("Content-Type:", resp.headers.get("Content-Type"))
                print("aiohttp charset:", resp.charset)

                if resp.status in RETRYABLE_STATUS_CODES:
                    raise aiohttp.ClientResponseError(
                        request_info=resp.request_info,
                        history=resp.history,
                        status=resp.status,
                        message="Retryable status",
                        headers=resp.headers,
                    )

                resp.raise_for_status()

                raw = await resp.read()

                # TODO: Investigate encoding issue.
                html = raw.decode("latin-1")

                try:
                    html = html.encode("latin-1").decode("utf-8")
                except UnicodeError:
                    pass

                return html

        except Exception as error:
            last_error = error

            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(delay)
                delay *= RETRY_BACKOFF

    raise RuntimeError(f"Failed to fetch {url}") from last_error


async def debug_request():
    '''Debug requesting a page with a target url'''
    async with make_session() as session:
        html = await fetch_html_from_url(session, TARGET_URL)
        print(html[:500])

if __name__ == "__main__":
    TARGET_URL = "https://argentina.indymedia.org/news/2005/03/275355.php"
    asyncio.run(debug_request())