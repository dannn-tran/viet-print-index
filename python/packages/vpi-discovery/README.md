# vpi-discovery

`vpi-discovery` enumerates assets from source sites. It currently targets two
distinct discovery flows: PDF links listed on a web page and page images
listed by a Veridian catalogue. The caller chooses the flow directly; there is
no generic source dispatcher.

Discovery returns URLs and source metadata. It does not download asset
contents, write files, or register results in a catalog. A separate workflow
or capability can consume the returned URLs to download assets.

The web-page operation receives a caller-owned `HttpClient` protocol. Veridian
discovery receives a `VeridianClient` protocol, implemented by
`HttpVeridianClient` over that same generic HTTP capability. The workflow
creates and closes the concrete HTTP client and configures timeout, retries,
backoff, and request pacing. The Veridian client owns source-specific query
parameters and decoding; discovery owns response parsing and date selection.
The HTTP client encodes query parameters when it issues a request.

```python
class HttpClient(Protocol):
    def fetch_text(
        self, url: str, *, encoding: str,
        query_params: Mapping[str, str] | None = None,
    ) -> str: ...
```

The source-specific client exposes the two meaningful Veridian requests:

```python
class VeridianClient(Protocol):
    def fetch_catalogue_html(self, title_id: str) -> str: ...
    def fetch_issue_html(self, issue_id: str) -> str: ...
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


class VeridianDiscovery:
    def __init__(self, client: VeridianClient, image_server_url: str): ...

    def enumerate_issues(
        self, title_id: str, from_date: date, to_date: date
    ) -> Iterator[Either[VeridianDiscoveryError, VeridianIssue]]: ...
```

Each matching catalogue record is yielded in source order as either
`Err(VeridianDiscoveryError)` or `Ok(VeridianIssue(...))`. The error variants
identify an invalid encoded catalogue date, a missing or mismatched
`documentOID`, missing page-collection metadata, or an invalid numeric page
entry. Issue pages are fetched as iteration advances. HTTP and other client
failures still propagate as exceptions.
`Either[E, A]` is the shared `Err[E] | Ok[A]` type from `vpi-contracts`.

Construct `HttpVeridianClient(veridian_base_url, http)` and then
`VeridianDiscovery(veridian_client, image_server_url)` at the composition
boundary. The client and image-server URL are stable configuration; title ID
and date bounds are inputs to each `enumerate_issues()` call. HTTP adapter tests
assert base URLs, query parameters, and Latin-1 decoding. Discovery tests stub
the named Veridian operations directly.

The issue and page identifiers come from the source. They preserve information
the existing workflow uses to identify pages and construct local paths; they
do not establish a new publication identity contract.

## Provisional code layout

```text
src/vpi_discovery/
  web_page.py   # enumerate_web_page_pdfs
  veridian.py   # VeridianDiscovery
  http.py       # caller-owned HTTP client protocol
  veridian_client.py # Veridian request protocol and HTTP adapter
  models.py     # VeridianIssue and VeridianPage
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
