# Image processing

`vpi.images` owns local image normalization and PDF page rendering. It has no
job-runner, event-store, or cloud-storage dependency.

`ImageNormalizationJob.execute` reads supported PNG/JPEG images and PDFs under
an input root, writes normalized raster images and rendered PDF pages under a
separate output root, and returns counts plus per-output metadata. Each output
record contains its source and output relative paths and inversion/review
flags. Very dark images are inverted, midtone images are flagged for review,
and other images are preserved. Existing output files are kept. PDF pages are
rendered as numbered PNG files at the configured DPI.

The lower-level `ImageNormalization` functions can also classify, invert, and
render bytes for callers that own their own selection or storage policies.
