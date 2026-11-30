"""SQLite storage for sites, buildings, label records, print jobs and settings.

One database file is shared by everyone who uses the web app. A label's print
count comes from the print records of jobs that were not undone.
"""
import datetime as dt
import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sites (code TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS buildings (
    site TEXT NOT NULL REFERENCES sites(code), code TEXT NOT NULL, name TEXT NOT NULL,
    created TEXT NOT NULL, PRIMARY KEY (site, code));
CREATE TABLE IF NOT EXISTS labels (
    site TEXT NOT NULL, bld TEXT NOT NULL, seq INTEGER NOT NULL,
    manual_url TEXT, manual_src TEXT, notes TEXT, PRIMARY KEY (site, bld, seq));
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user TEXT, printer TEXT, size TEXT,
    site TEXT, bld TEXT, job_type TEXT, first_ref TEXT, last_ref TEXT, count INTEGER,
    reprints INTEGER, skipped INTEGER, status TEXT NOT NULL DEFAULT 'Sent', undone_at TEXT,
    source_job_id INTEGER REFERENCES jobs(id), initial_print_opened INTEGER NOT NULL DEFAULT 0,
    skipped_refs TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS prints (
    job_id INTEGER NOT NULL REFERENCES jobs(id), site TEXT NOT NULL, bld TEXT NOT NULL,
    seq INTEGER NOT NULL, ref TEXT NOT NULL, url TEXT NOT NULL, reprint INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS prints_label ON prints (site, bld, seq);
"""

FAULT_REPORTING_BASE_URL = "https://essential.com/space_reference/faultreporting"

DEFAULTS = {
    "base_url": FAULT_REPORTING_BASE_URL,
    "label_printer": "",
    "max_job": "1000",
    "sizes": json.dumps([{"name": "Pharmacy 80 x 35", "w": 80, "h": 35}]),
}

MAX_SEQ = 99999


class DataError(Exception):
    pass


_BACKUP_TABLES = {"settings", "sites", "buildings", "labels", "jobs", "prints"}


def validate_database(path):
    """Check that a database is readable, structurally complete and internally sound."""
    database = Path(path).resolve()
    if not database.is_file():
        raise DataError(f"Database file does not exist: {database}")

    try:
        with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                detail = result[0] if result else "no integrity result"
                raise DataError(f"Database integrity check failed: {detail}")

            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
            missing = _BACKUP_TABLES - tables
            if missing:
                raise DataError(
                    "Database is missing required tables: " + ", ".join(sorted(missing)))

            violations = conn.execute("PRAGMA foreign_key_check").fetchmany(1)
            if violations:
                raise DataError("Database contains foreign-key violations.")
    except sqlite3.Error as exc:
        raise DataError(f"Database could not be validated: {exc}") from exc

    return True


def backup_database(source_path, backup_path):
    """Create an atomic, consistent SQLite snapshot without stopping writers."""
    source = Path(source_path).resolve()
    backup = Path(backup_path).resolve()
    if source == backup:
        raise DataError("The backup path must be different from the active database.")
    if not source.is_file():
        raise DataError(f"Database file does not exist: {source}")
    if not backup.parent.is_dir():
        raise DataError(f"Backup folder does not exist: {backup.parent}")

    fd, temporary_path = tempfile.mkstemp(
        prefix=f".{backup.name}.", suffix=".tmp", dir=backup.parent)
    os.close(fd)
    try:
        source_uri = f"{source.as_uri()}?mode=ro"
        with sqlite3.connect(source_uri, uri=True) as live, \
                sqlite3.connect(temporary_path) as snapshot:
            live.backup(snapshot)
        validate_database(temporary_path)
        os.replace(temporary_path, backup)
    except (OSError, sqlite3.Error) as exc:
        raise DataError(f"Could not create database backup: {exc}") from exc
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)

    return backup


def restore_database(backup_path, destination_path):
    """Restore a validated backup to a new file, never replacing an existing file."""
    backup = Path(backup_path).resolve()
    destination = Path(destination_path).resolve()
    if backup == destination:
        raise DataError("The restore destination must be different from the backup.")
    if not destination.parent.is_dir():
        raise DataError(f"Restore folder does not exist: {destination.parent}")

    validate_database(backup)
    fd, temporary_path = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    destination_created = False
    try:
        with open(backup, "rb") as source, open(temporary_path, "wb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)
            target.flush()
            os.fsync(target.fileno())
        validate_database(temporary_path)

        # O_EXCL makes the no-overwrite rule hold even if another process races us.
        destination_fd = os.open(
            destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        destination_created = True
        try:
            with os.fdopen(destination_fd, "wb") as target, open(temporary_path, "rb") as source:
                while chunk := source.read(1024 * 1024):
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        except Exception:
            if destination.exists():
                destination.unlink()
            destination_created = False
            raise

        validate_database(destination)
    except FileExistsError as exc:
        raise DataError(f"Restore destination already exists: {destination}") from exc
    except DataError:
        if destination_created:
            destination.unlink(missing_ok=True)
        raise
    except (OSError, sqlite3.Error) as exc:
        if destination_created:
            destination.unlink(missing_ok=True)
        raise DataError(f"Could not restore database copy: {exc}") from exc
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)

    return destination


def ref_for(site, bld, n):
    return f"{site}{bld}{int(n):05d}"


def join_url(base, ref):
    base = (base or "").strip()
    if not base.endswith("/"):
        base += "/"
    return base + ref


def now():
    return dt.datetime.now().replace(microsecond=0).isoformat(sep=" ")


class Store:
    def __init__(self, path):
        self.path = path
        with self.conn() as c:
            c.executescript(SCHEMA)
            job_columns = {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}
            if "source_job_id" not in job_columns:
                c.execute("ALTER TABLE jobs ADD COLUMN source_job_id INTEGER REFERENCES jobs(id)")
            if "initial_print_opened" not in job_columns:
                c.execute("ALTER TABLE jobs ADD COLUMN initial_print_opened INTEGER NOT NULL DEFAULT 0")
            if "skipped_refs" not in job_columns:
                c.execute("ALTER TABLE jobs ADD COLUMN skipped_refs TEXT NOT NULL DEFAULT '[]'")
            for k, v in DEFAULTS.items():
                c.execute("INSERT OR IGNORE INTO settings VALUES (?, ?)", (k, v))
            if not c.execute("SELECT 1 FROM sites").fetchone():
                c.execute("INSERT INTO sites VALUES ('ST', 'St Thomas''')")
                c.execute("INSERT INTO buildings VALUES ('ST', '050', 'North Wing', ?)", (now(),))

    def conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    # ---------- settings ----------
    def settings(self):
        with self.conn() as c:
            s = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}
        s["sizes"] = json.loads(s.get("sizes") or DEFAULTS["sizes"])
        s["max_job"] = int(s.get("max_job") or 1000)
        return s

    def save_settings(self, data):
        out = {}
        if "base_url" in data:
            base = str(data["base_url"]).strip()
            if not re.match(r"^https?://[^\s/]+", base, re.I) or " " in base:
                raise DataError("The base URL must start with https:// and have no spaces.")
            out["base_url"] = base
        if "label_printer" in data:
            out["label_printer"] = str(data["label_printer"]).strip()[:120]
        if "max_job" in data:
            try:
                m = int(data["max_job"])
            except (TypeError, ValueError):
                raise DataError("Max labels per job must be a whole number.")
            if not 1 <= m <= 5000:
                raise DataError("Max labels per job must be from 1 to 5000.")
            out["max_job"] = str(m)
        if "sizes" in data:
            sizes = []
            for s in data["sizes"]:
                name = str(s.get("name", "")).strip()
                try:
                    w, h = float(s["w"]), float(s["h"])
                except (KeyError, TypeError, ValueError):
                    raise DataError("Each label size needs a width and height in mm.")
                if not name:
                    raise DataError("Each label size needs a name.")
                if not (20 <= w <= 300 and 10 <= h <= 200):
                    raise DataError(f"{name}: width must be 20 to 300 mm and height 10 to 200 mm.")
                sizes.append({"name": name, "w": w, "h": h})
            if not sizes:
                raise DataError("Keep at least one label size.")
            out["sizes"] = json.dumps(sizes)
        with self.conn() as c:
            for k, v in out.items():
                c.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (k, v))
        return self.settings()

    def size(self, name):
        sizes = self.settings()["sizes"]
        for s in sizes:
            if s["name"] == name:
                return s
        return sizes[0]

    # ---------- sites and buildings ----------
    def sites(self):
        with self.conn() as c:
            sites = [dict(r) for r in c.execute("SELECT code, name FROM sites ORDER BY code")]
            for s in sites:
                s["buildings"] = [dict(r) for r in c.execute(
                    "SELECT code, name FROM buildings WHERE site = ? ORDER BY code", (s["code"],))]
        return sites

    def building(self, site, bld):
        with self.conn() as c:
            r = c.execute("SELECT b.code, b.name, s.name AS site_name FROM buildings b JOIN sites s ON s.code = b.site "
                          "WHERE b.site = ? AND b.code = ?", (site, bld)).fetchone()
        return dict(r) if r else None

    def add_site_building(self, site, site_name, bld, bld_name):
        site, bld = (site or "").strip().upper(), (bld or "").strip()
        site_name, bld_name = (site_name or "").strip(), (bld_name or "").strip()
        if not re.fullmatch(r"[A-Z]{2}", site):
            raise DataError("Site code must be 2 letters, for example GH.")
        if not re.fullmatch(r"\d{3}", bld):
            raise DataError("Building code must be 3 digits, for example 010.")
        if not bld_name:
            raise DataError("Enter the building name.")
        with self.conn() as c:
            existing = c.execute("SELECT name FROM sites WHERE code = ?", (site,)).fetchone()
            if c.execute("SELECT 1 FROM buildings WHERE site = ? AND code = ?", (site, bld)).fetchone():
                raise DataError(f"{site}-{bld} already exists. Pick it from the list.")
            if not existing:
                if not site_name:
                    raise DataError("Enter the site name.")
                c.execute("INSERT INTO sites VALUES (?, ?)", (site, site_name))
            c.execute("INSERT INTO buildings VALUES (?, ?, ?, ?)", (site, bld, bld_name, now()))
        return {"site": site, "bld": bld}

    def last_used(self, site, bld):
        with self.conn() as c:
            r = c.execute("SELECT MAX(p.seq) FROM prints p JOIN jobs j ON j.id = p.job_id "
                          "WHERE j.status != 'Undone' AND p.site = ? AND p.bld = ?", (site, bld)).fetchone()
        return int(r[0] or 0)

    # ---------- labels ----------
    def print_counts(self, site, bld, seqs):
        """{seq: (count, last_printed)} for seqs that have been printed."""
        if not seqs:
            return {}
        lo, hi = min(seqs), max(seqs)
        with self.conn() as c:
            rows = c.execute("SELECT p.seq, COUNT(*) AS n, MAX(j.at) AS last FROM prints p JOIN jobs j ON j.id = p.job_id "
                             "WHERE j.status != 'Undone' AND p.site = ? AND p.bld = ? AND p.seq BETWEEN ? AND ? "
                             "GROUP BY p.seq", (site, bld, lo, hi)).fetchall()
        wanted = set(seqs)
        return {r["seq"]: (r["n"], r["last"]) for r in rows if r["seq"] in wanted}

    def manual_urls(self, site, bld, seqs):
        if not seqs:
            return {}
        with self.conn() as c:
            rows = c.execute("SELECT seq, manual_url, manual_src FROM labels WHERE site = ? AND bld = ? "
                             "AND seq BETWEEN ? AND ? AND manual_url IS NOT NULL AND manual_url != ''",
                             (site, bld, min(seqs), max(seqs))).fetchall()
        return {r["seq"]: (r["manual_url"], r["manual_src"]) for r in rows}

    def url_for(self, site, bld, n, base_url=None, manual=None):
        ref = ref_for(site, bld, n)
        if manual:
            return manual
        stored = self.manual_urls(site, bld, [n]).get(n)
        if stored:
            return stored[0]
        return join_url(base_url if base_url is not None else self.settings()["base_url"], ref)

    def recent(self, site, bld, count=10):
        with self.conn() as c:
            rows = c.execute(
                "SELECT p.seq, p.ref, p.url, COUNT(*) AS n, MAX(j.at) AS last, "
                "(SELECT user FROM jobs j2 JOIN prints p2 ON p2.job_id = j2.id WHERE p2.site = p.site AND p2.bld = p.bld "
                " AND p2.seq = p.seq AND j2.status != 'Undone' ORDER BY j2.id DESC LIMIT 1) AS user "
                "FROM prints p JOIN jobs j ON j.id = p.job_id WHERE j.status != 'Undone' AND p.site = ? AND p.bld = ? "
                "GROUP BY p.seq ORDER BY MAX(j.id) DESC, p.seq DESC LIMIT ?", (site, bld, count)).fetchall()
        return [dict(r) for r in rows]

    # ---------- jobs ----------
    def create_job(self, site, bld, job_type, labels, user, printer, size_name, manual=None,
                   source_job_id=None):
        """labels: list of (seq, ref, url, is_reprint). manual: (seq, url, source) or None."""
        reprints = sum(1 for lb in labels if lb[3])
        with self.conn() as c:
            if source_job_id is not None:
                source = c.execute("SELECT status FROM jobs WHERE id = ?", (source_job_id,)).fetchone()
                if not source or source["status"] == "Undone":
                    raise DataError("This job was undone. Start a new job from the labels page to confirm and log the print.")
            cur = c.execute(
                "INSERT INTO jobs (at, user, printer, size, site, bld, job_type, first_ref, last_ref, count, reprints, skipped, source_job_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                (now(), user, printer, size_name, site, bld, job_type, labels[0][1], labels[-1][1],
                 len(labels), reprints, source_job_id))
            job_id = cur.lastrowid
            c.executemany("INSERT INTO prints VALUES (?, ?, ?, ?, ?, ?, ?)",
                          [(job_id, site, bld, s, ref, url, int(rp)) for s, ref, url, rp in labels])
            if manual:
                seq, url, src = manual
                c.execute("INSERT INTO labels (site, bld, seq, manual_url, manual_src) VALUES (?, ?, ?, ?, ?) "
                          "ON CONFLICT(site, bld, seq) DO UPDATE SET manual_url = excluded.manual_url, "
                          "manual_src = excluded.manual_src", (site, bld, seq, url, src))
        return job_id

    def set_skipped(self, job_id, skipped_refs):
        skipped_refs = list(skipped_refs)
        with self.conn() as c:
            c.execute("UPDATE jobs SET skipped = ?, skipped_refs = ? WHERE id = ?",
                      (len(skipped_refs), json.dumps(skipped_refs), job_id))

    def job(self, job_id):
        with self.conn() as c:
            j = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not j:
                return None
            j = dict(j)
            j["skipped_refs"] = json.loads(j["skipped_refs"] or "[]")
            j["labels"] = [dict(r) for r in c.execute(
                "SELECT seq, ref, url, reprint FROM prints WHERE job_id = ? ORDER BY seq, rowid", (job_id,))]
        return j

    def undo_job(self, job_id):
        with self.conn() as c:
            r = c.execute("UPDATE jobs SET status = 'Undone', undone_at = ? WHERE id = ? AND status != 'Undone'", (now(), job_id))
            if not r.rowcount:
                raise DataError("That job is already undone or does not exist.")

    def claim_initial_print(self, job_id):
        """Allow the first-job print dialog to open at most once across browsers."""
        with self.conn() as c:
            result = c.execute(
                "UPDATE jobs SET initial_print_opened = 1 WHERE id = ? AND initial_print_opened = 0",
                (job_id,))
            return result.rowcount == 1

    def jobs(self, limit=None):
        q = "SELECT * FROM jobs ORDER BY id DESC" + (" LIMIT ?" if limit else "")
        with self.conn() as c:
            jobs = [dict(r) for r in c.execute(q, (limit,) if limit else ())]
            label_refs = {}
            skipped_refs = {}
            for row in c.execute("SELECT job_id, seq, ref FROM prints ORDER BY job_id, seq, rowid"):
                label_refs.setdefault(row["job_id"], []).append(row["ref"])
        for job in jobs:
            job["label_refs"] = label_refs.get(job["id"], [])
            job["skipped_refs"] = json.loads(job["skipped_refs"] or "[]")
        return jobs

    def building_rows(self, site, bld):
        """One row per label ever printed or given a manual URL, for the Excel export."""
        with self.conn() as c:
            rows = c.execute(
                "SELECT p.seq, COUNT(*) AS n, MIN(j.at) AS first, MAX(j.at) AS last FROM prints p "
                "JOIN jobs j ON j.id = p.job_id WHERE j.status != 'Undone' AND p.site = ? AND p.bld = ? GROUP BY p.seq",
                (site, bld)).fetchall()
            stats = {r["seq"]: dict(r) for r in rows}
            lastjob = {r["seq"]: dict(r) for r in c.execute(
                "SELECT p.seq, j.user, j.printer, p.url FROM prints p JOIN jobs j ON j.id = p.job_id "
                "WHERE j.status != 'Undone' AND p.site = ? AND p.bld = ? ORDER BY j.id", (site, bld))}
            manual = {r["seq"]: dict(r) for r in c.execute(
                "SELECT seq, manual_url, manual_src, notes FROM labels WHERE site = ? AND bld = ?", (site, bld))}
        out = []
        for seq in sorted(set(stats) | set(manual)):
            st, lj, m = stats.get(seq, {}), lastjob.get(seq, {}), manual.get(seq, {})
            n = st.get("n", 0)
            out.append({"ref": ref_for(site, bld, seq), "seq": seq, "url": lj.get("url", ""),
                        "manual_url": m.get("manual_url") or "", "manual_src": m.get("manual_src") or "",
                        "status": "Reprinted" if n > 1 else ("Printed" if n else "Not printed"), "count": n,
                        "first": st.get("first"), "last": st.get("last"), "user": lj.get("user") or "",
                        "printer": lj.get("printer") or "", "notes": m.get("notes") or ""})
        return out
