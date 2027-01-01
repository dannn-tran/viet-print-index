// A standalone macOS CLI for recognizing text in caller-selected images.
import Foundation
import ImageIO
import Vision

struct OCRResult: Encodable {
    let path: String
    let engine = "apple-vision"
    let language: String
    let status: String
    let text: String
    let error: String?
}

let usage = """
Usage: apple-vision-ocr [--language LANGUAGE] [--] IMAGE [IMAGE ...]
       apple-vision-ocr --list-languages

Writes one JSON object per image to stdout. Default language: en-US.
"""

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data("Error: \(message)\n".utf8))
    exit(2)
}

func requestForLanguage(_ language: String) throws -> VNRecognizeTextRequest {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    let supported = try request.supportedRecognitionLanguages()
    guard supported.contains(language) else {
        throw NSError(domain: "AppleVisionOCR", code: 1,
                      userInfo: [NSLocalizedDescriptionKey: "unsupported recognition language: \(language)"])
    }
    request.recognitionLanguages = [language]
    request.usesLanguageCorrection = true
    return request
}

func recognize(_ path: String, language: String, request: VNRecognizeTextRequest) -> OCRResult {
    do {
        let url = URL(fileURLWithPath: path)
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              CGImageSourceGetCount(source) > 0 else {
            throw NSError(domain: "AppleVisionOCR", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "cannot read image"])
        }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
        let rawOrientation = (properties?[kCGImagePropertyOrientation] as? NSNumber)?.uint32Value ?? 1
        guard let orientation = CGImagePropertyOrientation(rawValue: rawOrientation) else {
            throw NSError(domain: "AppleVisionOCR", code: 3,
                          userInfo: [NSLocalizedDescriptionKey: "invalid EXIF orientation"])
        }
        try VNImageRequestHandler(url: url, orientation: orientation).perform([request])
        let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
        let text = lines.joined(separator: "\n")
        return OCRResult(path: path, language: language, status: text.isEmpty ? "empty" : "text_found", text: text, error: nil)
    } catch {
        return OCRResult(path: path, language: language, status: "error", text: "", error: error.localizedDescription)
    }
}

var language = "en-US"
var paths: [String] = []
var arguments = Array(CommandLine.arguments.dropFirst())
var positionalOnly = false
while !arguments.isEmpty {
    let argument = arguments.removeFirst()
    if !positionalOnly && argument == "--" { positionalOnly = true; continue }
    if !positionalOnly && argument == "--help" { print(usage); exit(0) }
    if !positionalOnly && argument == "--list-languages" {
        guard arguments.isEmpty && paths.isEmpty && language == "en-US" else { fail("--list-languages cannot be combined with other arguments") }
        do {
            let request = VNRecognizeTextRequest()
            request.recognitionLevel = .accurate
            for item in try request.supportedRecognitionLanguages().sorted() { print(item) }
            exit(0)
        } catch { fail(error.localizedDescription) }
    }
    if !positionalOnly && argument == "--language" {
        guard !arguments.isEmpty, !arguments[0].hasPrefix("-") else { fail("--language requires a language code") }
        language = arguments.removeFirst()
        continue
    }
    if !positionalOnly && argument.hasPrefix("-") { fail("unknown option: \(argument)") }
    paths.append(argument)
}
guard !paths.isEmpty else { fail("provide at least one image path; use --help for usage") }
let request: VNRecognizeTextRequest
do { request = try requestForLanguage(language) } catch { fail(error.localizedDescription) }
let encoder = JSONEncoder()
encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
var hadError = false
for path in paths {
    let result = recognize(path, language: language, request: request)
    if result.status == "error" { hadError = true }
    do {
        let data = try encoder.encode(result)
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    } catch { fail("could not encode result: \(error.localizedDescription)") }
}
exit(hadError ? 2 : 0)
