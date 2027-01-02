# Image processing

`vpi.images` provides raster image normalization and PDF page rendering. It
has no filesystem job, event-store, or cloud-storage dependency.

`PdfPageRenderer.open` opens PDFs from a path using file-backed access and
returns a closeable renderer. Callers render one decoded page at a time with
`renderPage`; they own page naming and output destinations. The returned
`BufferedImage` can be assessed or inverted directly without encoding and
decoding it first. The renderer must be closed after use.

`ImageNormalization.assess` predicts whether image bytes are likely inverted,
uncertain, or likely normal. `ImageNormalization.invert` changes pixels using
an explicit `ImageFormat`; `ImageNormalization.invertIfDark` composes assessment
with that transformation and returns bytes plus the source assessment. Callers
own filenames and storage policies.

Classification uses mean BT.601 luma. The current provisional cutoffs invert
values below 30, flag values from 30 through 114 for review, and preserve values
from 115 upward. These values have not been calibrated against a labeled scan
set.
