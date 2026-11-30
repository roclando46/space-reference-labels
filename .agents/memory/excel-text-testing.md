---
name: Excel text regression testing
description: XML newline normalization when round-tripping workbook text with openpyxl.
---

Workbook round-trip tests should allow XML carriage-return normalization to line
feeds while still requiring literal string cells and no formula XML elements.

**Why:** The project's openpyxl XML writer/parser combination normalizes a stored
carriage return on reload; exact carriage-return equality incorrectly rejects an
otherwise safe text export.

**How to apply:** Include carriage-return-prefixed payloads in formula-injection
tests, but normalize expected newlines when checking their reloaded values.
