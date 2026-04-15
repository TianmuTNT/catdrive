import base64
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


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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

        # Checksum of plaintext zst (verified after download+decrypt)
        checksum = _sha256(zst_path)
        click.echo(f"SHA-256: {checksum}")

        # Split into plaintext chunks BEFORE encryption
        click.echo("Splitting into chunks...")
        plain_chunks = chunker.split(zst_path, temp_dir)
        zst_path.unlink()
        click.echo(f"  {len(plain_chunks)} chunk(s)")

        # One-time hybrid key exchange
        click.echo("Key exchange: X25519+MLKEM768...")
        pub_keys, priv_keys = crypto.generate_keypair()
        sym_key, eph_pk_bytes, ml_ct = crypto.perform_key_exchange(pub_keys)

        # Encrypt and upload each chunk independently
        click.echo("Encrypting and uploading chunks...")
        chunk_entries = {}
        for i, chunk_path in enumerate(plain_chunks, 1):
            # Read plaintext chunk
            plain_data = chunk_path.read_bytes()
            chunk_path.unlink()

            # Encrypt with per-chunk nonce and AAD
            aad = crypto.build_chunk_aad(eph_pk_bytes, ml_ct, i)
            enc_data = crypto.encrypt_chunk(sym_key, plain_data, aad)
            del plain_data  # free memory early

            # Write encrypted chunk to temp file
            enc_chunk_path = temp_dir / f"enc_chunk_{i}"
            enc_chunk_path.write_bytes(enc_data)

            # Compute SHA-256 of encrypted chunk (for per-chunk integrity)
            chunk_hash = _sha256_bytes(enc_data)
            del enc_data

            # Upload
            click.echo(f"  [{i}/{len(plain_chunks)}] Uploading ({_human_size(enc_chunk_path.stat().st_size)})...")
            url = catbox.upload_file(enc_chunk_path)
            enc_chunk_path.unlink()
            click.echo(f"  [{i}/{len(plain_chunks)}] -> {url}")

            chunk_entries[str(i)] = {"url": url, "sha256": chunk_hash}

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
            "chunks": chunk_entries,
            "crypto_header": {
                "x25519_ephemeral_pk": base64.b64encode(eph_pk_bytes).decode(),
                "mlkem_ciphertext": base64.b64encode(ml_ct).decode(),
            },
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
        # Recover symmetric key from crypto header + private keys
        eph_pk_bytes = base64.b64decode(entry["crypto_header"]["x25519_ephemeral_pk"])
        ml_ct = base64.b64decode(entry["crypto_header"]["mlkem_ciphertext"])
        sym_key = crypto.recover_key(entry["keypair"]["private"], eph_pk_bytes, ml_ct)

        # Download, verify, and decrypt each chunk
        chunk_count = len(entry["chunks"])
        zst_path = temp_dir / f"{entry['name']}.zst"
        click.echo(f"Downloading and decrypting {chunk_count} chunk(s)...")

        with open(zst_path, "wb") as zst_out:
            for i in range(1, chunk_count + 1):
                chunk_info = entry["chunks"][str(i)]
                chunk_url = chunk_info["url"]
                expected_hash = chunk_info["sha256"]

                # Download encrypted chunk
                enc_chunk_path = temp_dir / f"enc_chunk_{i}"
                click.echo(f"  [{i}/{chunk_count}] Downloading...")
                catbox.download_file(chunk_url, enc_chunk_path)

                # Verify per-chunk SHA-256 IMMEDIATELY (early failure)
                actual_hash = _sha256(enc_chunk_path)
                if actual_hash != expected_hash:
                    raise click.ClickException(
                        f"Chunk {i} integrity check failed! "
                        f"Expected {expected_hash}, got {actual_hash}. "
                        f"The chunk may have been tampered with."
                    )
                click.echo(f"  [{i}/{chunk_count}] SHA-256 verified ✓")

                # Decrypt chunk with AAD
                enc_data = enc_chunk_path.read_bytes()
                enc_chunk_path.unlink()
                aad = crypto.build_chunk_aad(eph_pk_bytes, ml_ct, i)
                plain_data = crypto.decrypt_chunk(sym_key, enc_data, aad)
                del enc_data

                # Append decrypted plaintext to zst file
                zst_out.write(plain_data)
                del plain_data
                click.echo(f"  [{i}/{chunk_count}] Decrypted ✓")

        # Verify overall checksum of reconstructed zst
        checksum = _sha256(zst_path)
        if checksum != entry["checksum"]:
            raise click.ClickException(
                f"Overall checksum mismatch! Expected {entry['checksum']}, got {checksum}"
            )
        click.echo(f"Overall checksum verified: {checksum}")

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
