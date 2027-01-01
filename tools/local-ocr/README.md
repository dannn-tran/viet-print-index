# Local Apple Vision OCR

`apple_vision_ocr.swift` is a standalone macOS command that runs Apple's
Vision text recognizer on one or more image files. It requires Swift from Xcode
or the Command Line Tools and does not call a network service.

Build and inspect the available languages:

```sh
mkdir -p .local/bin
swiftc tools/local-ocr/apple_vision_ocr.swift -o .local/bin/apple-vision-ocr
.local/bin/apple-vision-ocr --list-languages
```

Run it on selected normalized pages:

```sh
.local/bin/apple-vision-ocr --language vi-VT \
  data/normalized/issue-001/001.png \
  data/normalized/issue-001/002.png \
  > data/local-ocr/results.jsonl
```

The default language is `en-US`. The command writes one JSON object per input
image to stdout. Each object includes the input path, `engine` (`apple-vision`),
language, status, recognized text, and an error message when recognition
failed. It continues after per-image errors and exits with status 2 if any
image failed. Use `--` before an input path that begins with `-`.

This is currently a standalone local utility. The Scala
`download-normalize-ocr` workflow uses Google Vision's asynchronous batch API,
GCS staging, and Vision response JSON with page/word geometry. This Swift
command returns synchronous flat text and does not provide that response
format or geometry, so it is not currently a selectable OCR backend for the
workflow.

If both backends become supported by `run`, keep one workflow template and
select a typed OCR provider in TOML. This command should return per-image
outcomes; the document-helper workflow caller should map them to document
assets and own completion and resume state. The Vision provider can keep its
batch submission and later output sync behavior. Provider-specific settings
should stay inside their config variants.
