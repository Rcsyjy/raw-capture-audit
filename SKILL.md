---
name: raw-capture-audit
description: Audit local DNG metadata before comparing RAW captures or film simulations. Distinguishes Bayer CFA, other mosaics, and LinearRaw while keeping the photo offline. Use when evaluating a DNG file from an iPhone camera prototype or RAW workflow.
---

# RAW Capture Audit

1. Run `python3 scripts/raw_capture_audit.py "/path/to/capture.dng"` from this skill's directory. The CLI only reads the supplied file. Do not upload captures, print their paths in shared reports, or request a camera roll export.
2. Report the verdict with the DNG version and the exact image-directory evidence: photometric tag, Bayer pattern if present, and image dimensions. Treat previews and auxiliary directories as separate from raw image data.
3. Explain the verdict conservatively. `bayer-cfa` describes an encoded regular 2×2 Bayer mosaic; `linear-raw` means a LinearRaw directory, not specifically Apple ProRAW. Do not infer single exposure, zero ISP processing, sensor bit depth from storage bits, or API choice from DNG tags. If the file is mixed or inconclusive, preserve that result.
4. If the developer is checking an iPhone capture pipeline, collect the app's selected AVFoundation format and its Bayer/ProRAW predicates using the same camera and session. Compare multiple film renders from the same DNG rather than from separate captures. Never imply the file audit replaced device testing.

See [README](README.md) for the quickstart, meaning of each verdict, and primary-source references.
