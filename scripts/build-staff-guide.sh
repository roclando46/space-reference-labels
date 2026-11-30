#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

source_html="artifacts/space-reference-labels/labels_app/documents/staff-guide.html"
served_pdf="artifacts/space-reference-labels/labels_app/documents/staff-guide.pdf"
generated_pdf="generated-artifacts/space-reference-labels-user-guide.pdf"
build_dir="generated-artifacts/staff-guide-build"
dated_html="$build_dir/staff-guide.html"

if command -v chromium >/dev/null 2>&1; then
  chromium_bin="$(command -v chromium)"
elif [[ -x /repl/tools/bin/chromium ]]; then
  chromium_bin="/repl/tools/bin/chromium"
else
  echo "Chromium is required to build the staff guide PDF." >&2
  exit 1
fi

mkdir -p "$build_dir" "$(dirname "$generated_pdf")" "$(dirname "$served_pdf")"
revision_date="$(date '+%d %B %Y')"
python - "$source_html" "$dated_html" "$revision_date" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1])
destination = Path(sys.argv[2])
revision = sys.argv[3]
html = source.read_text(encoding="utf-8")
if "{{REVISION_DATE}}" not in html:
    raise SystemExit(f"Revision date placeholder not found in {source}")
destination.write_text(
    html.replace("{{REVISION_DATE}}", revision),
    encoding="utf-8",
)
PY

pdf_path="$(realpath "$generated_pdf")"
html_path="$(realpath "$dated_html")"
"$chromium_bin" \
  --headless \
  --no-sandbox \
  --disable-dev-shm-usage \
  --disable-gpu \
  --no-pdf-header-footer \
  --user-data-dir="$(realpath "$build_dir")/chromium-profile" \
  --print-to-pdf="$pdf_path" \
  "file://$html_path"

if [[ ! -s "$generated_pdf" ]] || [[ "$(head -c 5 "$generated_pdf")" != "%PDF-" ]]; then
  echo "Chromium did not produce a valid staff guide PDF." >&2
  exit 1
fi
cp "$generated_pdf" "$served_pdf"
echo "Built staff guide revision $revision_date"
echo "Updated $generated_pdf and $served_pdf"
