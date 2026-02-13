import json
from pathlib import Path

METADATA_FILE = "metadatas.json"


def _get_path() -> Path:
    return Path.cwd() / METADATA_FILE


def load_all() -> dict:
    """Load the entire metadata store."""
    path = _get_path()
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_entry(uuid: str, entry: dict) -> None:
    """Add or update a metadata entry."""
    data = load_all()
    data[uuid] = entry
    _get_path().write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_entry(uuid: str) -> dict:
    """Load a single metadata entry by UUID."""
    data = load_all()
    if uuid not in data:
        raise KeyError(f"UUID not found: {uuid}")
    return data[uuid]


def list_entries() -> dict:
    """List all metadata entries."""
    return load_all()
