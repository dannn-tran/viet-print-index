# Scala packages

This directory contains the Scala discovery, OCR, and jobs packages. They share
one Mill build so jobs can depend directly on OCR while keeping each package's
source directory in place.

Run the complete build from this directory:

```sh
mill __.compile
mill __.test
```

The `jobs` module depends on `ocr`. Its `vpi.ocr` and GCS adapters live under
`jobs/jobs/integration/src` and are compiled by this shared build. The
standalone package builds remain available for package-local development;
cross-package integration uses this root build.
