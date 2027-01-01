# Scala packages

This directory contains the Scala discovery, image processing, OCR,
validation, and document-helper packages. They share one Mill build so
workflows can depend on focused capabilities while keeping each package's
source directory in place.

Run the complete build from this directory:

```sh
mill __.compile
mill __.test
```

The `documentHelper` module depends on `discovery`, `images`, `ocr`, and
`validation`. Its CLI and GCS/HTTP adapters live under
`document-helper/jobs/integration/src` and are compiled by this shared build.
The standalone package builds remain available for package-local development;
cross-package integration uses this root build.
