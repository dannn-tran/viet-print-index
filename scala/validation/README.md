# OCR image coverage validation

`vpi.validation.OcrImageCoverage.validate` compares local extracted page images
with Vision OCR JSON files. It matches only from each response's
`context.uri`; response order is never used as an identity hint.

By default, a local image is identified by its parent directory as the issue
and its filename. A URI is identified by its final two path segments (issue,
filename). `localIssueSegmentFromEnd` and `UriIdentityRule` make those layout
assumptions explicit and configurable. URI path segments supply the identity;
query strings and fragments are ignored. Matching is exact and case-sensitive.
Ambiguous local identities are reported and are not counted as matched.
Literal spaces in `context.uri` paths are accepted and decoded for matching.

The validator recursively reads `.json` files. A JSON document may contain a
Vision `responses` array or one response object. Batch identity is the first
directory under the OCR root; for a JSON file directly under that root, its
basename is the batch identity. Response indexes in exceptions are zero-based
within the JSON response array.

Text coverage and geometry are independent. Missing or whitespace-only
`fullTextAnnotation.text` is reported separately. Page geometry means positive
page width and height; word geometry means at least one word has a usable
four-point `boundingBox` or `boundingPoly`. Each expectation can be disabled
independently with `GeometryExpectation`.

The result includes overall, issue, and batch counts, exception records with
source locations, and `matchedPairs` for manual scan/OCR inspection. The
validator does not visually inspect scans or choose a layout-aware sample;
manual inspection must still include complex multi-column/article pages and a
continuation page.

The text report names each count separately (for example, `empty text
responses: 0; missing text responses: 20`) so the values cannot be mistaken
for ratios.

Example API call:

```scala
val report = OcrImageCoverage.validate(
  OcrImageCoverageSettings(
    imageRoot = Path.of("data/doi-moi/images"),
    ocrRoot = Path.of("data/doi-moi/ocr"),
    uriIdentityRule = UriIdentityRule(issueSegmentFromEnd = 2, filenameSegmentFromEnd = 1),
    geometryExpectation = GeometryExpectation(page = true, word = true),
  )
)
println(OcrImageCoverage.renderText(report))
```

This package provides validation logic only. It does not alter OCR data, images,
or the document-helper job state.
