import tarfile
import zstandard as zstd
from pathlib import Path


ZSTD_LEVEL = 3


def compress(paths: list[Path], name: str, temp_dir: Path) -> tuple[Path, str]:
    """Compress input paths into a .zst file. Returns (zst_path, file_type)."""
    if len(paths) == 1 and paths[0].is_file():
        file_type = "single"
        zst_path = temp_dir / f"{name}.zst"
        _compress_single(paths[0], zst_path)
    else:
        # Multiple files or directory -> tar first
        file_type = "folder"
        tar_path = temp_dir / f"{name}.tar"
        _create_tar(paths, tar_path)
        zst_path = temp_dir / f"{name}.tar.zst"
        _compress_single(tar_path, zst_path)
        tar_path.unlink()
    return zst_path, file_type


def decompress(zst_path: Path, file_type: str, output_dir: Path) -> None:
    """Decompress a .zst file back to original files."""
    if file_type == "single":
        # Output filename: strip .zst extension
        out_name = zst_path.stem
        out_path = output_dir / out_name
        _decompress_single(zst_path, out_path)
    else:
        tar_path = output_dir / "archive.tar"
        _decompress_single(zst_path, tar_path)
        _extract_tar(tar_path, output_dir)
        tar_path.unlink()


def _compress_single(input_path: Path, output_path: Path) -> None:
    cctx = zstd.ZstdCompressor(level=ZSTD_LEVEL)
    with open(input_path, "rb") as fin, open(output_path, "wb") as fout:
        cctx.copy_stream(fin, fout)


def _decompress_single(input_path: Path, output_path: Path) -> None:
    dctx = zstd.ZstdDecompressor()
    with open(input_path, "rb") as fin, open(output_path, "wb") as fout:
        dctx.copy_stream(fin, fout)


def _create_tar(paths: list[Path], tar_path: Path) -> None:
    with tarfile.open(tar_path, "w") as tar:
        for p in paths:
            tar.add(p, arcname=p.name)


def _extract_tar(tar_path: Path, output_dir: Path) -> None:
    with tarfile.open(tar_path, "r") as tar:
        tar.extractall(output_dir, filter="data")
