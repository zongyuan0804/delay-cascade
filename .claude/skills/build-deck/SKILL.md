---
name: build-deck
description: Rebuild the final slide deck (PPTX + PDF) from the pipeline JSON files and check it visually.
---
# Build the deck

1. `bash final/rebuild.sh` runs the deck script (pptxgenjs; every number read from JSON), then exports the PDF with Keynote.
2. Render pages to PNG (`pymupdf`) and look at every page: overflow, overlaps, charts readable.
3. Speaker notes live in `final/speaker_notes.md` (`## Slide N:` sections) and are written into the PPTX notes.
4. Validate: `python <pptx skill>/scripts/office/validate.py final/Delay_Cascade_Final.pptx`.
