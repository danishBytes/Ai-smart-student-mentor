# ADR 0007: Unicode PDF fonts are configured, not bundled

- Status: Accepted (`services/report_service.py`)
- Date: 2026-11-21

## Decision
`REPORT_FONT_DIR` points to a folder with Noto Sans (Latin) and Noto Sans Devanagari TTF files. When present, reports embed them with Devanagari as a fallback font and enable HarfBuzz text shaping if the optional `uharfbuzz` package is installed. Without fonts the generator falls back to Latin-1 core fonts and replaces unsupported characters instead of failing.

## Consequences
Fonts were not added to the repository in this pass (downloading them was not permitted in this session). Deployment must provide the font files; without `uharfbuzz`, Devanagari glyphs render but complex conjuncts and vowel signs may be positioned incorrectly.
