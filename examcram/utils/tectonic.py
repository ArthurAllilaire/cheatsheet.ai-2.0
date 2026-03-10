"""Tectonic discovery and optional downloader."""

from __future__ import annotations

from pathlib import Path
import os
import platform
import shutil
import stat
import tarfile
import tempfile
import zipfile
import hashlib

import httpx
from platformdirs import user_data_dir

DATA_DIR = Path(user_data_dir("examcram", "examcram"))
BIN_DIR = DATA_DIR / "bin"


def _effective_bin_dir() -> Path:
    try:
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        return BIN_DIR
    except PermissionError:
        fallback = Path.cwd() / ".examcram" / "bin"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


class TectonicError(RuntimeError):
    pass


def tectonic_binary_path() -> Path:
    return _effective_bin_dir() / ("tectonic.exe" if os.name == "nt" else "tectonic")


def find_tectonic() -> Path | None:
    found = shutil.which("tectonic")
    if found:
        return Path(found)
    local = tectonic_binary_path()
    if local.exists():
        return local
    return None


def _asset_url() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    tag = "tectonic%400.15.0"
    if system == "linux" and machine in {"x86_64", "amd64"}:
        return f"https://github.com/tectonic-typesetting/tectonic/releases/download/{tag}/tectonic-0.15.0-x86_64-unknown-linux-gnu.tar.gz"
    if system == "darwin" and machine in {"arm64", "aarch64"}:
        return f"https://github.com/tectonic-typesetting/tectonic/releases/download/{tag}/tectonic-0.15.0-aarch64-apple-darwin.tar.gz"
    if system == "darwin" and machine in {"x86_64", "amd64"}:
        return f"https://github.com/tectonic-typesetting/tectonic/releases/download/{tag}/tectonic-0.15.0-x86_64-apple-darwin.tar.gz"
    if system == "windows" and machine in {"x86_64", "amd64"}:
        return f"https://github.com/tectonic-typesetting/tectonic/releases/download/{tag}/tectonic-0.15.0-x86_64-pc-windows-msvc.zip"
    raise TectonicError(f"Unsupported platform: {system}/{machine}")


def download_tectonic(dest: Path | None = None) -> Path:
    """Download tectonic binary payload.

    This stores the payload as-is at destination; extraction is intentionally left
    explicit for safety and can be extended when packaging install tooling.
    """
    url = _asset_url()
    target = dest or (_effective_bin_dir() / url.rsplit("/", 1)[-1])
    with httpx.stream("GET", url, timeout=120) as response:
        response.raise_for_status()
        with target.open("wb") as fh:
            for chunk in response.iter_bytes():
                fh.write(chunk)
    return target


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _extract_and_install(archive_path: Path) -> Path:
    dest = tectonic_binary_path()
    with tempfile.TemporaryDirectory(prefix="examcram-tectonic-") as td:
        tmp = Path(td)
        if archive_path.suffix == ".zip":
            with zipfile.ZipFile(archive_path) as zf:
                zf.extractall(tmp)
        else:
            with tarfile.open(archive_path, "r:*") as tf:
                tf.extractall(tmp)

        candidates = list(tmp.rglob("tectonic")) + list(tmp.rglob("tectonic.exe"))
        if not candidates:
            raise TectonicError(f"No tectonic binary found in archive: {archive_path}")

        chosen = candidates[0]
        shutil.copy2(chosen, dest)
        make_executable(dest)
    return dest


def ensure_tectonic() -> Path:
    existing = find_tectonic()
    if existing:
        return existing
    try:
        archive = download_tectonic()
    except httpx.HTTPError as exc:
        raise TectonicError(
            "Failed to download tectonic (network/DNS issue). "
            "Install tectonic manually and ensure it is on PATH."
        ) from exc
    archive_hash = sha256_file(archive)
    checksum_url = f"{_asset_url()}.sha256sum"
    try:
        response = httpx.get(checksum_url, timeout=15)
        if response.status_code == 200:
            expected = response.text.strip().split()[0]
            if expected and expected != archive_hash:
                raise TectonicError(
                    "Downloaded tectonic archive failed checksum verification"
                )
    except httpx.HTTPError:
        # Best effort verification if checksum endpoint is unavailable.
        pass
    return _extract_and_install(archive)


def make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
