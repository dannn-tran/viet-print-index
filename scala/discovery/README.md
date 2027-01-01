# vpi-discovery (Scala)

Scala 3.3 implementation of the current source discovery package. It uses
sttp client 3.11.1 with Cats Effect and FS2, plus Cats 2.12 for traversal. It has two
explicit entry points: web-page PDF links and Veridian catalogue issues. It
returns URLs and source metadata; downloading and persistence are outside this
module.

## Build and test

From this directory, with JDK 11+ and Mill 1.1.6:

```sh
mill __.compile
mill __.test
```

## Veridian

The source-facing `VeridianClient[F]` owns catalogue and issue requests. Its HTTP
implementation takes an sttp `Uri` and injected backend, sends source query
parameters, and decodes the response as ISO-8859-1. The caller owns URI parsing,
the backend lifetime, and any timeout or retry policy.

`VeridianDiscovery[F].enumerateIssues()` returns an `fs2.Stream[F, Either[...]]`.
The catalogue request starts when the stream is consumed. Matching issue pages
are fetched one at a time as downstream pulls, so taking only part of the stream
stops further issue requests. Issue IDs are deduplicated while the stream is
consumed. The catalogue and each issue response are buffered as text for HTML
parsing; the stream is over issue results, not response bytes. HTTP operations
use sttp's `Response[Either[String, String]]`: non-success status and body are
available in the response, while network failures remain in `F`'s error
channel as sttp exceptions.

The stream yields one `Either` per matching catalogue record, in catalogue
order. Invalid issue dates, malformed issue pages, and non-success HTTP status
responses are typed `Left` values. Per-page metadata is transformed with Cats `traverse`; its
result retains the `Vector` collection shape and stops at the first invalid
entry. Tests use sttp's Cats Effect `SttpBackendStub` to check exact requests
without a live server.

## Web-page PDF links

`WebPagePdfLinks.enumerate[F]()` takes an sttp `Uri`, fetches one index page, resolves relative PDF
links against its URL, removes duplicates, and preserves first-seen order. It
returns `F[Response[Either[String, Vector[String]]]]`; network failures remain
in `F`'s error channel.
