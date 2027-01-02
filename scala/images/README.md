# Image processing

`vpi.images` provides raster image normalization and PDF page rendering. It
has no filesystem job, event-store, or cloud-storage dependency.

`PdfPageRenderer.open` opens PDFs from a path using file-backed access and
returns a closeable renderer. Callers render one PNG page at a time with
`renderPng`; they own page naming and output destinations. The renderer must be
closed after use.

The lower-level `ImageNormalization` functions classify and invert image bytes
for callers that own their own selection or storage policies.
