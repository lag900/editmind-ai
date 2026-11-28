"""Asset Librarian: licensed asset acquisition, indexing, retrieval.

Local-first index in SQLite. Every asset carries source, author, license,
commercial-use flag, attribution, hash and tags (spec section 15). The
first verified provider is Wikimedia Commons (public API, licenses in
file metadata). Acquisition always records the license it observed; it
never claims rights it did not see.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import time
from pathlib import Path

import os

ASSETS_ROOT = Path(os.environ.get(
    "EDITMIND_ASSETS_ROOT",
    Path(__file__).resolve().parent.parent.parent / "assets"))
DB_PATH = ASSETS_ROOT / "library.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
  asset_id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  path TEXT NOT NULL,
  source TEXT NOT NULL,
  source_url TEXT NOT NULL,
  author TEXT,
  license TEXT NOT NULL,
  commercial_use INTEGER,
  attribution_required INTEGER,
  description TEXT,
  tags TEXT,
  duration REAL,
  sha256 TEXT NOT NULL UNIQUE,
  byte_size INTEGER NOT NULL,
  acquired_at TEXT NOT NULL
);
"""

COMMONS_API = "https://commons.wikimedia.org/w/api.php"


def _db() -> sqlite3.Connection:
    ASSETS_ROOT.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(_SCHEMA)
    return conn


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def import_file(path: str, category: str, source: str, source_url: str,
                license_name: str, author: str = "",  # noqa: A002 - spec wording
                commercial_use: bool | None = None,
                attribution_required: bool | None = None,
                description: str = "", tags: list[str] | None = None) -> dict:
    """Import a local file into the library with license metadata.
    Deduplicates by content hash. Never overwrites the source file."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(path)
    digest = _sha256(src)
    conn = _db()
    existing = conn.execute("SELECT asset_id, path FROM assets WHERE sha256=?",
                            (digest,)).fetchone()
    if existing:
        conn.close()
        return {"asset_id": existing[0], "path": existing[1], "deduplicated": True}
    dest_dir = ASSETS_ROOT / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.resolve() != src.resolve():
        dest.write_bytes(src.read_bytes())
    asset_id = f"asset-{digest[:12]}"
    conn.execute(
        "INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (asset_id, category, str(dest), source, source_url, author,
         license_name,
         None if commercial_use is None else int(commercial_use),
         None if attribution_required is None else int(attribution_required),
         description, json.dumps(tags or []), None, digest,
         dest.stat().st_size, time.strftime("%Y-%m-%dT%H:%M:%S%z")))
    conn.commit()
    conn.close()
    return {"asset_id": asset_id, "path": str(dest), "deduplicated": False}


def search(query: str, category: str | None = None,
           commercial_only: bool = False) -> list[dict]:
    """Keyword search over description/tags/category. Semantic embedding
    search (sentence-transformers + FAISS) is the planned upgrade; this
    baseline is honest substring matching."""
    conn = _db()
    sql = "SELECT asset_id, category, path, license, description, tags FROM assets"
    clauses, args = [], []
    if category:
        clauses.append("category=?")
        args.append(category)
    if commercial_only:
        clauses.append("commercial_use=1")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    q = query.lower()
    results = []
    for asset_id, cat, path, lic, desc, tags in rows:
        haystack = f"{cat} {desc or ''} {tags or ''}".lower()
        if all(word in haystack for word in q.split()):
            results.append({"asset_id": asset_id, "category": cat, "path": path,
                            "license": lic, "description": desc,
                            "tags": json.loads(tags or "[]")})
    return results


def acquire_from_commons(titles: list[str], category: str) -> list[dict]:
    """Download files from Wikimedia Commons with license metadata from
    the API. Only files whose license we can read are imported."""
    from urllib.parse import quote
    titles_param = quote("|".join(f"File:{t}" for t in titles))
    out = subprocess.run(
        ["curl", "-sS", f"{COMMONS_API}?action=query&titles={titles_param}"
         "&prop=imageinfo&iiprop=url|size|extmetadata&format=json"],
        capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    imported = []
    for page in data["query"]["pages"].values():
        info = (page.get("imageinfo") or [None])[0]
        if not info:
            continue
        meta = info.get("extmetadata", {})
        license_name = meta.get("LicenseShortName", {}).get("value")
        if not license_name:
            continue  # no readable license: do not import
        url = info["url"].split("?")[0]
        filename = url.rsplit("/", 1)[-1]
        tmp = Path("/tmp") / filename
        subprocess.run(["curl", "-sSL", "-o", str(tmp), url], check=True)
        artist = meta.get("Artist", {}).get("value", "")
        import re
        artist = re.sub(r"<[^>]*>", "", artist).strip()
        desc = re.sub(r"<[^>]*>", "", meta.get("ImageDescription", {}).get("value", "")).strip()
        free = license_name.lower() in ("public domain", "cc0") or "cc by" in license_name.lower()
        imported.append(import_file(
            str(tmp), category, source="wikimedia_commons", source_url=url,
            license_name=license_name, author=artist,
            commercial_use=free,
            attribution_required="cc by" in license_name.lower(),
            description=desc, tags=[category, "wikimedia-commons"]))
    return imported


def stats() -> dict:
    conn = _db()
    total = conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
    by_cat = dict(conn.execute(
        "SELECT category, COUNT(*) FROM assets GROUP BY category").fetchall())
    by_lic = dict(conn.execute(
        "SELECT license, COUNT(*) FROM assets GROUP BY license").fetchall())
    conn.close()
    return {"total": total, "by_category": by_cat, "by_license": by_lic}
