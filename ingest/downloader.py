"""Safe wheel downloader and zip extractor (T11).

Security guarantees:
- Downloads binary wheels only (no sdists, no setup.py execution).
- Verifies SHA-256 against official PyPI JSON metadata.
- Never installs or imports downloaded packages.
- Rejects zip-slip path traversal, absolute paths, drive letters, and symlinks.
"""

from __future__ import annotations

import hashlib
import json
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from packaging.version import InvalidVersion, Version

from ingest.allowlist import fetch_allowed_bytes, fetch_allowed_text

MAX_UNCOMPRESSED_BYTES = 250 * 1024 * 1024  # 250 MB per wheel
MAX_FILES_PER_WHEEL = 10_000


class UnsafeArchiveError(ValueError):
    """Raised when a wheel archive contains traversal paths, symlinks, or bombs."""


@dataclass(frozen=True)
class WheelArtifact:
    library: str
    version: str
    filename: str
    url: str
    sha256: str


def list_minor_line_versions(
    library: str,
    *,
    min_version: str,
    max_minors: int = 10,
) -> list[str]:
    """Fetch PyPI JSON and return the latest patch release per minor line >= min_version."""
    _, raw = fetch_allowed_text(f"https://pypi.org/pypi/{library}/json")
    data = json.loads(raw)
    floor = Version(min_version)
    by_minor: dict[tuple[int, int], Version] = {}

    for ver_str, files in data.get("releases", {}).items():
        if not files or all(f.get("yanked", False) for f in files):
            continue
        try:
            ver = Version(ver_str)
        except InvalidVersion:
            continue
        if ver.is_prerelease or ver.is_devrelease or ver.is_postrelease or ver < floor:
            continue
        key = (ver.major, ver.minor)
        if key not in by_minor or ver > by_minor[key]:
            by_minor[key] = ver

    selected = sorted(by_minor.values())
    if len(selected) > max_minors:
        # Always keep the oldest needed minor line + most recent lines.
        selected = [selected[0], *selected[-(max_minors - 1) :]]
    return [str(v) for v in selected]


def select_wheel_metadata(library: str, version: str) -> WheelArtifact:
    """Pick the best pure-Python or compatible wheel URL and SHA-256 from PyPI JSON."""
    _, raw = fetch_allowed_text(f"https://pypi.org/pypi/{library}/{version}/json")
    data = json.loads(raw)
    wheels = [u for u in data.get("urls", []) if u.get("packagetype") == "bdist_wheel"]
    if not wheels:
        raise ValueError(f"No wheel found on PyPI for {library}=={version}")

    def _rank(item: dict[str, object]) -> tuple[int, str]:
        fname = str(item.get("filename", ""))
        if fname.endswith("py3-none-any.whl"):
            return (0, fname)
        if "none-any.whl" in fname:
            return (1, fname)
        if "cp312" in fname and "win_amd64" in fname:
            return (2, fname)
        if "cp312" in fname and "manylinux" in fname:
            return (3, fname)
        return (4, fname)

    chosen = min(wheels, key=_rank)
    sha256 = str(chosen.get("digests", {}).get("sha256", ""))
    if len(sha256) != 64:
        raise ValueError(f"Missing SHA-256 digest for {chosen.get('filename')}")
    return WheelArtifact(
        library=library,
        version=version,
        filename=str(chosen["filename"]),
        url=str(chosen["url"]),
        sha256=sha256,
    )


def download_wheel(artifact: WheelArtifact, dest_dir: Path) -> Path:
    """Download a wheel from allowlisted PyPI hosts and verify its SHA-256 hash."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / artifact.filename
    if target.exists():
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest == artifact.sha256:
            return target
    _, content = fetch_allowed_bytes(artifact.url, timeout=60.0)
    actual_sha = hashlib.sha256(content).hexdigest()
    if actual_sha != artifact.sha256:
        raise ValueError(
            f"SHA-256 mismatch for {artifact.filename}: expected {artifact.sha256}, "
            f"got {actual_sha}"
        )
    target.write_bytes(content)
    return target


def safe_extract_wheel(wheel_path: Path, target_dir: Path) -> list[Path]:
    """Safely extract ``.py`` and ``.pyi`` files from a wheel without installing/importing."""
    target_dir.mkdir(parents=True, exist_ok=True)
    root = target_dir.resolve()
    extracted: list[Path] = []
    total_bytes = 0

    with zipfile.ZipFile(wheel_path, "r") as zf:
        members = zf.infolist()
        if len(members) > MAX_FILES_PER_WHEEL:
            raise UnsafeArchiveError(f"Wheel exceeds file count limit ({MAX_FILES_PER_WHEEL}).")
        for info in members:
            name = info.filename
            if name.startswith(("/", "\\")) or "\\" in name:
                raise UnsafeArchiveError(f"Unsafe absolute or backslash path in wheel: {name!r}")
            posix = PurePosixPath(name)
            if ".." in posix.parts:
                raise UnsafeArchiveError(f"Path traversal detected in wheel: {name!r}")
            if len(posix.parts) > 0 and ":" in posix.parts[0]:
                raise UnsafeArchiveError(f"Drive-prefixed path detected in wheel: {name!r}")
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise UnsafeArchiveError(f"Symlink entry rejected in wheel: {name!r}")
            if info.is_dir():
                continue
            total_bytes += info.file_size
            if total_bytes > MAX_UNCOMPRESSED_BYTES:
                raise UnsafeArchiveError("Wheel uncompressed size exceeds safety limit.")
            if posix.suffix not in {".py", ".pyi"}:
                continue
            dest = (root / Path(*posix.parts)).resolve()
            if not dest.is_relative_to(root):
                raise UnsafeArchiveError(f"Resolved path escapes target directory: {name!r}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as out:
                out.write(src.read())
            extracted.append(dest)

    return extracted
