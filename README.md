# RAW Capture Audit

**Is this DNG still a Bayer mosaic, or does it contain linear RAW?**

An offline verifier and Agent Skill for camera-app developers and film-simulation workflows. A `.dng` extension alone does not distinguish a Bayer capture from a LinearRaw image. Inspect the encoded image directories before comparing two render paths or claiming your app starts from Bayer RAW.

## Run in 30 seconds

Requires Python 3.10+. No packages, account, API key, or network access.

```sh
python examples/demo.py
python scripts/raw_capture_audit.py "/path/to/capture.dng"
python -m unittest discover -s tests -v
```

On Windows, use `py -3` instead of `python` if needed. The first command generates two **synthetic metadata fixtures** locally; it does not use a real photo. The two sample verdicts are `bayer-cfa` (RGGB) and `linear-raw`. The CLI returns JSON: exit 0 means the supported metadata was read, even if inconclusive; exit 2 means the file could not be audited.

| Verdict | What the metadata says |
| --- | --- |
| `bayer-cfa` | CFA photometric tag, square 2×2 layout, and one of the four RGB Bayer orders. |
| `linear-raw` | LinearRaw photometric tag. Does not identify the vendor or capture pipeline. |
| `other-cfa-or-unspecified` | CFA tag, but a regular RGB Bayer pattern cannot be established. |
| `mixed` | More than one raw classification appears. Inspect each directory. |
| `unknown` | No supported full-resolution RAW candidate was recognized. |

The report walks IFD0, the next-IFD chain, and SubIFDs. It reports the photometric value, dimensions, bits stored per sample, compression tag, and black/white level when present. It skips non-primary subfile types and non-RAW photometric values rather than classifying a JPEG preview. GPS/EXIF pointers, camera owner, serial number, paths, and filenames are not included in the JSON. The DNG itself is **not** anonymized; share only the report if you want to keep the capture private.

## Reproduce the two-phone check

Download either public CC0 sample below and pass it to the CLI above. The photos are not bundled. Both raw directories are 4032 × 3024; their layouts are different.

| Public DNG sample | CLI verdict | Raw directory | Photometric tag | Bayer pattern |
| --- | --- | --- | --- | --- |
| [Google Pixel 4a](https://raw.pixls.us/data/Google/Pixel%204a/PXL_20201121_100251397.dng) | `bayer-cfa` | `IFD0/SubIFD0` | 32803 | RGGB |
| [Apple iPhone 12 Pro](https://raw.pixls.us/data/Apple/iPhone%2012%20Pro/IMG_1361.DNG) | `linear-raw` | `IFD0/SubIFD0` | 34892 | Not applicable |

These are observed results, cross-checked against ExifTool 13.50 and [Redlamp's public fixture list](https://redlamp.app/cameras#verified). In ExifTool, look for the `SubIFD` group, not the preview in `IFD0`. The Pixel's `CFAPattern2` is `0 1 1 2` with RGB planes `0 1 2`.

```sh
exiftool -a -G1 -s -n -PhotometricInterpretation -CFARepeatPatternDim -CFAPattern2 -CFAPlaneColor -ImageWidth -ImageHeight "sample.dng"
```

## An Agent Skill with an executable checker

Register this repository's `SKILL.md` using your agent client's skill-loading workflow, or point the agent at it directly. Try: “Audit this local DNG. Tell me the raw directory, exact evidence, and what remains unproven. Do not upload it.” The CLI supplies facts; the agent explains rather than guessing from an extension or an EXIF label. The file follows the Agent Skills format; the Python CLI was tested independently of any particular AI client.

For Grok Build, copy the `raw-capture-audit` directory (including `SKILL.md`, `scripts/`, and this README) into your project's `.agents/skills/` for the [Agents Window](https://docs.grok.com/build/agents-window/skills), or into `.grok/skills/` for the [Terminal UI](https://docs.grok.com/build/features/skills-plugins-marketplaces). For example, the terminal skill file should be at `.grok/skills/raw-capture-audit/SKILL.md`. These paths are documented by Grok Build; skill discovery and invocation in the client were not tested.

## iPhone film-camera acceptance test

1. Configure one physical camera and its photo output. Read `availableRawPhotoPixelFormatTypes` **after** wiring the capture session. Select a format using `isBayerRAWPixelFormat` and separately record the result of `isAppleProRAWPixelFormat`.
2. Save one capture as DNG and run the CLI. Keep the selected format, lens, and device/OS in your **private** test notes. If the result disagrees with the capture settings, inspect which file was saved; don't silently use a processed output.
3. Render one neutral image and two film looks **from that same DNG**. Keep crop and white balance fixed. Compare highlight roll-off, neutral tones, shadow noise and skin tones at the same exposure.
4. Report what passed on the tested device and lens. No camera/lens support is assumed. The repository does not capture, demosaic or render photos.

A correctly tagged file is not proof of a single exposure, absence of prior processing, or a particular capture API. This is a bounded parser for Classic TIFF DNG 1.x metadata. It does not validate compressed pixels, decode images, validate all DNG tags, inspect private maker notes, or support BigTIFF. Automated tests use synthetic fixtures. The public samples check saved-file classifications; neither validates the prototype on a device.

## References

- [Adobe DNG specification and resources](https://helpx.adobe.com/camera-raw/desktop/dng-and-file-formats/digital-negative.html)
- [Apple: Capturing photos in RAW and Apple ProRAW formats](https://developer.apple.com/documentation/avfoundation/capturing-photos-in-raw-and-apple-proraw-formats)
- [Agent Skills specification](https://agentskills.io/specification)

MIT licensed.
