"""Only registered runtime sources; no free SQL or unrestricted file tool."""
import csv
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SOURCE_PATHS = {
    "S01": "data/sources/S01_clinical/clinical_system.db",
    "S02": "data/sources/S02_revenue_cycle",
    "S03": "data/sources/S03_documents",
}
MAX_ROWS = 100
MAX_RESULT_BYTES = 65536


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_id(namespace: str, *parts) -> str:
    encoded = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return namespace + ":" + hashlib.sha256(encoded.encode()).hexdigest()


def bounded(value):
    if len(json.dumps(value, default=str).encode()) > MAX_RESULT_BYTES:
        raise ValueError("Result exceeds tool byte limit; request a smaller sample")
    return value


class Sources:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.paths = {key: self.root / value for key, value in SOURCE_PATHS.items()}
        for key, path in self.paths.items():
            self._validate(key, path)

    def _validate(self, source_id, path):
        base = self.paths[source_id]
        resolved = path.resolve(strict=True)
        if resolved != path.absolute() or not resolved.is_relative_to(self.root):
            raise ValueError("Symlink, junction or escaped source path")
        if source_id == "S01":
            if resolved != base or not resolved.is_file():
                raise ValueError("Only registered SQLite source is allowed")
        elif not resolved.is_relative_to(base):
            raise ValueError("Path outside registered source")
        return resolved

    def file(self, source_id, name):
        if source_id not in ("S02", "S03") or Path(name).name != name or ":" in name or "\\" in name:
            raise ValueError("Expected a source-local filename")
        if Path(name).suffix.lower() != (".csv" if source_id == "S02" else ".pdf"):
            raise ValueError("Unsupported source file")
        path = self._validate(source_id, self.paths[source_id] / name)
        if path.suffix.lower() != (".csv" if source_id == "S02" else ".pdf") or not path.is_file():
            raise ValueError("Unsupported source file")
        return path

    def inventory(self):
        result = []
        for source_id, base in self.paths.items():
            files = [base] if source_id == "S01" else sorted(base.iterdir())
            for path in files:
                if source_id != "S01":
                    path = self.file(source_id, path.name)
                result.append(dict(source_id=source_id, path=path.relative_to(self.root).as_posix(),
                                   bytes=path.stat().st_size, fingerprint=fingerprint(path)))
        return bounded(result)

    @contextmanager
    def sqlite(self):
        path = self._validate("S01", self.paths["S01"])
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            connection.execute("PRAGMA query_only=ON")
            connection.enable_load_extension(False)
            connection.row_factory = sqlite3.Row
            # Bound VM work even for unexpectedly expensive source queries.
            steps = 0
            def budget():
                nonlocal steps
                steps += 1
                return int(steps > 1000)
            connection.set_progress_handler(budget, 1000)
            yield connection
        finally:
            connection.close()

    @staticmethod
    def limit(limit):
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
            raise ValueError("Sample limit must be 1..100")

    def tables(self):
        with self.sqlite() as connection:
            return bounded([row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")])

    def _table(self, table):
        if table not in self.tables():
            raise ValueError("Unknown source table")
        return '"' + table.replace('"', '""') + '"'

    def schema(self, table):
        quoted = self._table(table)
        with self.sqlite() as connection:
            return bounded({"columns": [dict(r) for r in connection.execute(f"PRAGMA table_info({quoted})")],
                            "foreign_keys": [dict(r) for r in connection.execute(f"PRAGMA foreign_key_list({quoted})")],
                            "row_count": connection.execute(f"SELECT count(*) FROM {quoted}").fetchone()[0]})

    def sample_table(self, table, limit=10):
        self.limit(limit)
        quoted = self._table(table)
        with self.sqlite() as connection:
            return bounded([dict(row) for row in connection.execute(f"SELECT * FROM {quoted} LIMIT ?", (limit,))])

    def sample_csv(self, name, limit=10):
        self.limit(limit)
        path = self.file("S02", name)
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = reader.fieldnames  # Consume header before physical-line accounting.
            rows = []
            while len(rows) < limit:
                start_line = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                rows.append({"physical_row": start_line, "values": row})
            return bounded({"fields": fields, "rows": rows})

    def pdf_asset(self, name):
        path = self.file("S03", name)
        return {"path": path.relative_to(self.root).as_posix(), "fingerprint": fingerprint(path),
                "bytes": path.stat().st_size}
