# Image processing

`vpi.images` provides raster image normalization and PDF page rendering. It
has no filesystem job, event-store, or cloud-storage dependency.

`PdfPageRenderer.render` owns PDFBox document lifetime and returns numbered PNG
`RenderedPage` values at the configured DPI.

The lower-level `ImageNormalization` functions classify and invert image bytes
for callers that own their own selection or storage policies.
