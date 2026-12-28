# vpi-discovery

`vpi-discovery` enumerates assets from source sites. It currently targets two
distinct discovery flows: PDF links listed on a web page and page images
listed by a Veridian catalogue. The caller chooses the flow directly; there is
no generic source dispatcher.

Discovery returns URLs and source metadata. It does not download asset
contents, write files, or register results in a catalog. A separate workflow
or capability can consume the returned URLs to download assets.

Both operations receive a caller-owned `HttpClient` protocol. The workflow
creates and closes its concrete client and configures its timeout, retries,
backoff, and request pacing. Discovery makes requests and parses responses; it
does not own those HTTP policies.

```python
class HttpClient(Protocol):
    def fetch_text(self, url: str, *, encoding: str) -> str: ...
```

## Web page PDF links

The web-page flow fetches one index page, extracts links to PDF files,
resolves relative links against the page URL, and deduplicates the results
while preserving their first-seen order.

```python
def enumerate_web_page_pdfs(
    page_url: str,
    *,
    http: HttpClient,
) -> tuple[str, ...]: ...
```

This shape covers the current Doi Moi, Indochine, Ngay Nay, and Phong Hoa
source configurations.

## Veridian catalogue pages

The Veridian flow reads catalogue records, filters issues by publication date,
fetches each matching issue page, and enumerates its native page images. Pages
are returned grouped by issue because issue identity and publication date are
shared by the pages in that issue.

```python
@dataclass(frozen=True)
class VeridianSource:
    veridian_base_url: str
    image_server_url: str
    title_id: str
    from_date: date
    to_date: date


@dataclass(frozen=True)
class VeridianPage:
    page_id: str
    url: str
    width: int
    height: int


@dataclass(frozen=True)
class VeridianIssue:
    issue_id: str
    published_on: date
    pages: tuple[VeridianPage, ...]


def enumerate_veridian_issues(
    source: VeridianSource,
    *,
    http: HttpClient,
) -> tuple[VeridianIssue, ...]: ...
```

The issue and page identifiers come from the source. They preserve information
the existing workflow uses to identify pages and construct local paths; they
do not establish a new publication identity contract.

## Provisional code layout

```text
src/vpi_discovery/
  web_page.py   # enumerate_web_page_pdfs
  veridian.py   # enumerate_veridian_issues
  http.py       # caller-owned HTTP client protocol
  models.py     # VeridianSource, VeridianIssue, and VeridianPage
```

HTTP and decoding failures from the client surface to the caller.
URL-sequence generation, explicit URL lists, and local directory enumeration
are outside this first scope. In particular, the current Thanh Nghi
configuration uses a URL sequence and is not covered yet.

## Checks

From the `python` directory:

```sh
uv run ruff check packages/vpi-discovery
uv run --package vpi-discovery python -m unittest discover -s packages/vpi-discovery/tests -v
```
