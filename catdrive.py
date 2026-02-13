import hashlib
import shutil
import uuid
from pathlib import Path

import click

import catbox
import chunker
import compressor
import crypto
import metadata


def _make_temp_dir() -> Path:
    d = Path("temps")
    d.mkdir(exist_ok=True)
    return d


def _cleanup(temp_dir: Path) -> None:
    if temp_dir.exists():
        shutil.rmtree(temp_dir)


def _sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _scan_structure(path: Path, prefix: str = "") -> list[str]:
    """Scan directory and return a tree-like structure list."""
    entries = []
    items = sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name))
    for i, item in enumerate(items):
        is_last = i == len(items) - 1
        connector = "└── " if is_last else "├── "
        if item.is_dir():
            entries.append(f"{prefix}{connector}{item.name}/")
            extension = "    " if is_last else "│   "
            entries.extend(_scan_structure(item, prefix + extension))
        else:
            size = _human_size(item.stat().st_size)
            entries.append(f"{prefix}{connector}{item.name} ({size})")
    return entries


def _human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f}{unit}" if unit != "B" else f"{size}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


@click.group()
def cli():
    """Catdrive — cloud storage CLI powered by catbox.moe"""
    pass


@cli.command()
@click.argument("paths")
@click.option("--name", default=None, help="Custom name for the upload")
def upload(paths: str, name: str | None):
    """Upload files/directories to catbox.

    PATHS: comma-separated file or directory paths.
    """
    path_list = [Path(p.strip()) for p in paths.split(",")]
    for p in path_list:
        if not p.exists():
            raise click.ClickException(f"Path does not exist: {p}")

    # Determine name
    if name is None:
        if len(path_list) == 1:
            name = path_list[0].name
        else:
            name = uuid.uuid4().hex[:8]

    temp_dir = _make_temp_dir()
    try:
        # Compress
        click.echo(f"Compressing '{name}'...")
        zst_path, file_type = compressor.compress(path_list, name, temp_dir)

        # Checksum before encryption
        checksum = _sha256(zst_path)
        click.echo(f"SHA-256: {checksum}")

        # Generate keypair and encrypt
        click.echo("Encrypting with X25519+MLKEM768...")
        pub_keys, priv_keys = crypto.generate_keypair()
        enc_path = temp_dir / f"{name}.enc"
        crypto.encrypt_file(pub_keys, zst_path, enc_path)
        zst_path.unlink()

        # Split into chunks
        click.echo("Splitting into chunks...")
        chunks = chunker.split(enc_path, temp_dir)
        enc_path.unlink()
        click.echo(f"  {len(chunks)} chunk(s)")

        # Upload each chunk
        click.echo("Uploading chunks...")
        chunk_urls = {}
        for i, chunk_path in enumerate(chunks, 1):
            click.echo(f"  [{i}/{len(chunks)}] Uploading {chunk_path.name}...")
            url = catbox.upload_file(chunk_path)
            chunk_urls[str(i)] = url
            click.echo(f"  [{i}/{len(chunks)}] -> {url}")

        # Build directory structure for folder type
        structure = None
        if file_type == "folder":
            if len(path_list) == 1 and path_list[0].is_dir():
                tree = _scan_structure(path_list[0])
                structure = [f"{path_list[0].name}/"] + tree
            else:
                structure = [p.name for p in path_list]

        # Save metadata
        entry_id = str(uuid.uuid4())
        entry = {
            "name": name,
            "type": file_type,
            "chunks": chunk_urls,
            "keypair": {
                "public": pub_keys,
                "private": priv_keys,
            },
            "checksum": checksum,
        }
        if structure is not None:
            entry["structure"] = structure
        metadata.save_entry(entry_id, entry)
        click.echo(f"Done! UUID: {entry_id}")

    finally:
        _cleanup(temp_dir)


@cli.command()
@click.argument("uuid_str")
@click.option("--output", "-o", default=".", help="Output directory")
def download(uuid_str: str, output: str):
    """Download and restore files by UUID from metadatas.json."""
    try:
        entry = metadata.load_entry(uuid_str)
    except KeyError as e:
        raise click.ClickException(str(e))

    output_dir = Path(output)
    output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = _make_temp_dir()

    try:
        # Download all chunks
        chunk_count = len(entry["chunks"])
        click.echo(f"Downloading {chunk_count} chunk(s)...")
        chunk_paths = []
        for i in range(1, chunk_count + 1):
            url = entry["chunks"][str(i)]
            chunk_path = temp_dir / f"chunk_{i}"
            click.echo(f"  [{i}/{chunk_count}] Downloading...")
            catbox.download_file(url, chunk_path)
            chunk_paths.append(chunk_path)

        # Merge chunks
        click.echo("Merging chunks...")
        enc_path = temp_dir / "merged.enc"
        chunker.merge(chunk_paths, enc_path)

        # Decrypt
        click.echo("Decrypting...")
        zst_path = temp_dir / f"{entry['name']}.zst"
        crypto.decrypt_file(entry["keypair"]["private"], enc_path, zst_path)
        enc_path.unlink()

        # Verify checksum
        checksum = _sha256(zst_path)
        if checksum != entry["checksum"]:
            raise click.ClickException(
                f"Checksum mismatch! Expected {entry['checksum']}, got {checksum}"
            )
        click.echo(f"Checksum verified: {checksum}")

        # Decompress
        click.echo("Decompressing...")
        compressor.decompress(zst_path, entry["type"], output_dir)
        zst_path.unlink()

        click.echo(f"Done! Files restored to: {output_dir}")

    finally:
        _cleanup(temp_dir)


@cli.command(name="list")
def list_cmd():
    """List all stored file entries."""
    entries = metadata.list_entries()
    if not entries:
        click.echo("No entries found.")
        return
    for uid, entry in entries.items():
        chunks = len(entry["chunks"])
        click.echo(f"  {uid}  {entry['name']}  ({entry['type']}, {chunks} chunk(s))")


@cli.command()
@click.argument("uuid_str")
def info(uuid_str: str):
    """Show detailed info for an entry, including directory structure."""
    try:
        entry = metadata.load_entry(uuid_str)
    except KeyError as e:
        raise click.ClickException(str(e))

    click.echo(f"Name:     {entry['name']}")
    click.echo(f"Type:     {entry['type']}")
    click.echo(f"Chunks:   {len(entry['chunks'])}")
    click.echo(f"Checksum: {entry['checksum']}")

    if "structure" in entry:
        click.echo("Structure:")
        for line in entry["structure"]:
            click.echo(f"  {line}")


if __name__ == "__main__":
    cli()
