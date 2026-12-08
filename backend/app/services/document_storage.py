from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4


def resolve_storage_path(storage_dir: Path, storage_key: str) -> Path:
    root = storage_dir.expanduser().resolve()
    path = (root / storage_key).resolve()
    if path.parent != root or Path(storage_key).name != storage_key:
        raise ValueError("The document storage key is invalid.")
    return path


def store_document_file(
    storage_dir: Path,
    storage_key: str,
    content: bytes,
) -> Path:
    root = storage_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = resolve_storage_path(root, storage_key)
    if destination.exists():
        raise FileExistsError("A document already exists for this storage key.")

    temporary_path = root / f".{storage_key}.{uuid4().hex}.tmp"
    try:
        with temporary_path.open("xb") as document_file:
            document_file.write(content)
            document_file.flush()
            os.fsync(document_file.fileno())
        os.replace(temporary_path, destination)
    finally:
        temporary_path.unlink(missing_ok=True)

    return destination
