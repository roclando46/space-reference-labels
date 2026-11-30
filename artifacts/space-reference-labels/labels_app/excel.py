"""Excel export: Settings, Sites, one sheet per site and building, and the Print Log.

Same sheet layout as the macro and Windows versions, so people can keep using the
workbook they know for reports.
"""
import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

BLUE, BLUE_INK = "CFE3F5", "1F4E79"
BUILDING_HEADERS = ["Space ref", "Sequence", "QR URL", "Manual QR URL", "Manual source", "Status",
                    "Print count", "First printed", "Last printed", "Printed by", "Printer", "Notes"]
BUILDING_WIDTHS = [14, 10, 40, 40, 24, 12, 11, 18, 18, 16, 26, 30]
LOG_HEADERS = ["Job", "When", "User", "Printer", "Label size", "Site", "Building", "First ref", "Last ref",
               "Labels", "Job type", "Reprints", "Skipped", "Status", "Undone at", "Reprint of",
               "Label references", "Skipped label references"]


def _when(v):
    if not v:
        return None
    try:
        return dt.datetime.fromisoformat(v)
    except ValueError:
        return v


def _skipped_refs(job):
    refs = job["skipped_refs"]
    if not job["skipped"]:
        return ""
    if len(refs) < job["skipped"]:
        if refs:
            return ", ".join(refs) + " (some references unavailable)"
        return "References unavailable for this older job"
    return ", ".join(refs)


def _header(ws, headers, widths):
    for i, h in enumerate(headers, start=1):
        c = ws.cell(1, i, h)
        c.font = Font(bold=True, color=BLUE_INK)
        c.fill = PatternFill("solid", fgColor=BLUE)
        ws.column_dimensions[c.column_letter].width = widths[i - 1] if i - 1 < len(widths) else 14
    ws.freeze_panes = "A2"


def _data_cell(ws, row, column, value):
    """Keep stored text literal: openpyxl otherwise infers leading '=' as a formula.

    Apply this at the export boundary, including to existing records, without
    changing the original text or the types of numbers and dates.
    """
    cell = ws.cell(row, column, value)
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def build_workbook(store):
    wb = Workbook()
    st = wb.active
    st.title = "Settings"
    s = store.settings()
    _header(st, ["Setting", "Value"], [28, 50])
    rows = [("Base URL", s["base_url"]), ("Label printer", s.get("label_printer", "")),
            ("Max labels per print job", s["max_job"]), ("Exported", dt.datetime.now().replace(microsecond=0))]
    for r, (k, v) in enumerate(rows, start=2):
        st.cell(r, 1, k)
        _data_cell(st, r, 2, v)
    st.cell(4 + len(rows), 1, "Label sizes").font = Font(bold=True)
    for i, h in enumerate(["Name", "Width mm", "Height mm"], start=1):
        st.cell(5 + len(rows), i, h).font = Font(bold=True)
    for r, size in enumerate(s["sizes"], start=6 + len(rows)):
        _data_cell(st, r, 1, size["name"])
        _data_cell(st, r, 2, size["w"])
        _data_cell(st, r, 3, size["h"])

    si = wb.create_sheet("Sites")
    _header(si, ["Site code", "Site name", "Building code", "Building name", "Sheet name", "Last sequence used"],
            [10, 24, 14, 24, 12, 18])
    r = 2
    sites = store.sites()
    for site in sites:
        for b in site["buildings"]:
            vals = [site["code"], site["name"], b["code"], b["name"], f"{site['code']}-{b['code']}",
                    store.last_used(site["code"], b["code"])]
            for c, v in enumerate(vals, start=1):
                cell = _data_cell(si, r, c, v)
                if c in (1, 3):
                    cell.number_format = "@"
            r += 1

    for site in sites:
        for b in site["buildings"]:
            ws = wb.create_sheet(f"{site['code']}-{b['code']}")
            _header(ws, BUILDING_HEADERS, BUILDING_WIDTHS)
            for i, row in enumerate(store.building_rows(site["code"], b["code"]), start=2):
                vals = [row["ref"], row["seq"], row["url"], row["manual_url"], row["manual_src"], row["status"],
                        row["count"], _when(row["first"]), _when(row["last"]), row["user"], row["printer"], row["notes"]]
                for c, v in enumerate(vals, start=1):
                    cell = _data_cell(ws, i, c, v)
                    if c in (8, 9) and v:
                        cell.number_format = "dd/mm/yyyy hh:mm"

    lg = wb.create_sheet("Print Log")
    _header(lg, LOG_HEADERS, [7, 18, 16, 26, 18, 7, 9, 14, 14, 8, 12, 9, 9, 9, 18, 12, 60, 60])
    for i, j in enumerate(reversed(store.jobs()), start=2):
        vals = [j["id"], _when(j["at"]), j["user"], j["printer"], j["size"], j["site"], j["bld"], j["first_ref"],
                j["last_ref"], j["count"], j["job_type"], j["reprints"], j["skipped"], j["status"],
                _when(j["undone_at"]), j["source_job_id"], ", ".join(j["label_refs"]),
                _skipped_refs(j)]
        for c, v in enumerate(vals, start=1):
            cell = _data_cell(lg, i, c, v)
            if c in (2, 15) and v:
                cell.number_format = "dd/mm/yyyy hh:mm"
            if c == 7:
                cell.number_format = "@"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
