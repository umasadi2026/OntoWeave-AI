"""Offline initialization: no LLM client or graph connection."""
import argparse
import json
from pathlib import Path
from uuid import uuid4
from ontoweave.contracts import SourceAsset
from ontoweave.repository import Repository, initialize_registries, connect
from ontoweave.sources import Sources, stable_id, SOURCE_PATHS


def initialize(root: Path):
    sources = Sources(root)
    inventory = sources.inventory()
    snapshot_id = stable_id("snapshot", inventory)
    run_id = "run:" + str(uuid4())
    runtime = root / "runtime"
    repository = Repository(runtime / "metadata.sqlite3")
    with connect(repository.path) as db:
        for source_id, source_type in (("S01", "sqlite_readonly"), ("S02", "csv_folder"), ("S03", "pdf_folder")):
            old = db.execute("SELECT source_type,registered_path FROM source_registry WHERE source_id=?", (source_id,)).fetchone()
            if old and old != (source_type, SOURCE_PATHS[source_id]):
                raise ValueError("Existing source registration differs")
            db.execute("INSERT OR IGNORE INTO source_registry VALUES (?,?,?)", (source_id, source_type, SOURCE_PATHS[source_id]))
    initialize_registries(runtime / "registries.sqlite3")
    repository.start_run(run_id, snapshot_id, inventory)
    for item in inventory:
        repository.put(SourceAsset(
            run_id=run_id, asset_id=stable_id("SourceAsset", item["source_id"], item["path"], item["fingerprint"]),
            source_id=item["source_id"], physical_name=Path(item["path"]).name,
            physical_type=Path(item["path"]).suffix.lstrip("."), source_location=item["path"],
            fingerprint=item["fingerprint"]))
    return {"run_id": run_id, "snapshot_id": snapshot_id, "registered_sources": 3,
            "physical_assets": len(inventory), "trusted_knowledge_seeded": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(json.dumps(initialize(args.root.resolve()), indent=2))
