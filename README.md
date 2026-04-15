# Catdrive

[中文文档](README_zh.md)

Cloud storage CLI tool powered by [catbox.moe](https://catbox.moe), featuring **zstd compression** and **hybrid X25519 + ML-KEM-768 post-quantum encryption**.

## Features

- **Upload** single files, directories, or multiple files (comma-separated)
- **Zstd compression** — fast, efficient compression with automatic tar for directories/multi-files
- **Hybrid encryption** — X25519 ECDH + ML-KEM-768 KEM combined via HKDF, encrypted with AES-256-GCM
- **Automatic chunking** — splits encrypted files into ≤200MB chunks for catbox upload limits
- **Retry logic** — up to 3 upload/download attempts per chunk
- **Metadata persistence** — stores all info (keys, URLs, checksums, directory structure) in `metadatas.json`
- **Integrity verification** — SHA-256 checksum verified on download before decompression

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Upload

```bash
# Single file
python catdrive.py upload myfile.txt

# Directory
python catdrive.py upload ./my_folder

# Multiple files (comma-separated)
python catdrive.py upload file1.txt,file2.txt,file3.txt

# Custom name
python catdrive.py upload myfile.txt --name backup
```

### Download

```bash
# Restore by UUID
python catdrive.py download <uuid>

# Restore to a specific directory
python catdrive.py download <uuid> -o ./restored
```

### List & Info

```bash
# List all entries
python catdrive.py list

# Show details (including directory structure)
python catdrive.py info <uuid>
```

### Example Output

```
> python catdrive.py info <uuid>
Name:     my_project
Type:     folder
Chunks:   3
Checksum: a1b2c3d4...
Structure:
  my_project/
  ├── src/
  │   ├── main.py (12.5KB)
  │   └── utils.py (3.2KB)
  ├── README.md (1.8KB)
  └── config.json (256B)
```

## Data Flow

```
Upload:  input → tar (if needed) → zstd → SHA-256 → chunk ≤200MB → encrypt each chunk (unique nonce + AAD) → SHA-256 per chunk → catbox.moe
Download: catbox.moe → verify SHA-256 per chunk (early failure) → decrypt each chunk (AAD verified) → merge plaintext → verify overall SHA-256 → zstd decompress → untar (if needed)
```

## Security

- **Hybrid post-quantum encryption** — X25519 ECDH + ML-KEM-768 KEM, combined via HKDF-SHA256 to derive AES-256-GCM key
- **Per-chunk encryption** — each 200MB chunk is encrypted with an independent nonce, preventing GCM counter overflow (>64GB safety)
- **Authenticated headers (AAD)** — the crypto header (ephemeral public key + MLKEM ciphertext) and chunk index are passed as AES-GCM associated data, ensuring any header tampering is immediately detected
- **Per-chunk integrity** — each encrypted chunk has an independent SHA-256 hash stored in metadata; a corrupted chunk is detected immediately after download without wasting bandwidth on subsequent chunks
- **Overall integrity** — SHA-256 of the original compressed file is verified after full decryption

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).
