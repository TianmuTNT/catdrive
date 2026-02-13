from pathlib import Path


CHUNK_SIZE = 200 * 1024 * 1024  # 200 MB


def split(file_path: Path, temp_dir: Path, chunk_size: int = CHUNK_SIZE) -> list[Path]:
    """Split a file into chunks of at most chunk_size bytes."""
    chunks = []
    index = 1
    with open(file_path, "rb") as f:
        while True:
            data = f.read(chunk_size)
            if not data:
                break
            chunk_path = temp_dir / f"chunk_{index}"
            chunk_path.write_bytes(data)
            chunks.append(chunk_path)
            index += 1
    return chunks


def merge(chunk_paths: list[Path], output_path: Path) -> None:
    """Reassemble ordered chunks into a single file."""
    with open(output_path, "wb") as out:
        for chunk_path in chunk_paths:
            with open(chunk_path, "rb") as f:
                while True:
                    data = f.read(8 * 1024 * 1024)  # 8MB read buffer
                    if not data:
                        break
                    out.write(data)
