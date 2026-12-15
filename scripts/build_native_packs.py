#!/usr/bin/env python3
"""Fetch and package upstream native language servers for desktop targets."""

import argparse
import gzip
import io
import json
import os
import shutil
import stat
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "Forge-Language-Server-Packs/1"
REPOSITORIES = {
    "rust": "rust-lang/rust-analyzer",
    "markdown": "artempyanykh/marksman",
}
ASSET_MAP = {
    "rust": {
        "linux-x64": "rust-analyzer-x86_64-unknown-linux-gnu.gz",
        "linux-arm64": "rust-analyzer-aarch64-unknown-linux-gnu.gz",
        "macos-x64": "rust-analyzer-x86_64-apple-darwin.gz",
        "macos-arm64": "rust-analyzer-aarch64-apple-darwin.gz",
        "windows-x64": "rust-analyzer-x86_64-pc-windows-msvc.zip",
        "windows-arm64": "rust-analyzer-aarch64-pc-windows-msvc.zip",
    },
    "markdown": {
        "linux-x64": "marksman-linux-x64",
        "linux-arm64": "marksman-linux-arm64",
        "macos-x64": "marksman-macos",
        "macos-arm64": "marksman-macos",
        "windows-x64": "marksman.exe",
    },
}


def safe_relative_path(value: str) -> PurePosixPath:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    components = normalized.split("/")
    if (
        not normalized
        or "\0" in normalized
        or path.is_absolute()
        or any(part in ("", ".", "..") for part in components)
        or ":" in components[0]
    ):
        raise ValueError(f"Unsafe archive path: {value!r}")
    return path


def request_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def latest_release(repository: str) -> dict:
    data = json.loads(
        request_bytes(f"https://api.github.com/repos/{repository}/releases/latest")
    )
    if not data.get("tag_name"):
        raise RuntimeError(f"Upstream release has no tag: {repository}")
    return data


def release_license_files(pack_id: str, repository: str, tag: str) -> dict[str, bytes]:
    if pack_id == "rust":
        names = ("LICENSE-APACHE", "LICENSE-MIT")
    else:
        names = ("LICENSE",)
    return {
        name: request_bytes(
            f"https://raw.githubusercontent.com/{repository}/{tag}/{name}"
        )
        for name in names
    }


def upstream_binary(pack_id: str, asset_name: str, payload: bytes) -> bytes:
    if asset_name.endswith(".gz"):
        return gzip.decompress(payload)
    if asset_name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            candidates = []
            for info in archive.infolist():
                safe_relative_path(info.filename.rstrip("/"))
                if not info.is_dir() and Path(info.filename).name.lower() in {
                    "rust-analyzer.exe",
                }:
                    candidates.append(info)
            if len(candidates) != 1:
                raise RuntimeError(
                    f"Expected one rust-analyzer.exe in {asset_name}, "
                    f"found {len(candidates)}"
                )
            return archive.read(candidates[0])
    return payload


def archive_payload(
    source_directory: Path,
    output_path: Path,
    archive_format: str,
) -> None:
    files = sorted(path for path in source_directory.rglob("*") if path.is_file())
    for file_path in files:
        safe_relative_path(file_path.relative_to(source_directory).as_posix())

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_format == "zip":
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path in files:
                relative = file_path.relative_to(source_directory).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                mode = stat.S_IMODE(file_path.stat().st_mode)
                info.create_system = 3
                info.external_attr = (mode & 0xFFFF) << 16
                archive.writestr(info, file_path.read_bytes())
    elif archive_format == "tar.gz":
        with tarfile.open(output_path, "w:gz", format=tarfile.PAX_FORMAT) as archive:
            for file_path in files:
                relative = file_path.relative_to(source_directory).as_posix()
                info = archive.gettarinfo(str(file_path), arcname=relative)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mtime = 0
                with file_path.open("rb") as source:
                    archive.addfile(info, source)
    else:
        raise ValueError(f"Unsupported archive format: {archive_format}")


def build(out_dir: Path) -> list[dict]:
    catalog = json.loads((ROOT / "catalog.json").read_text())
    by_id = {pack["id"]: pack for pack in catalog["packs"]}
    artifacts = []

    for pack_id, targets in ASSET_MAP.items():
        release = latest_release(REPOSITORIES[pack_id])
        repository = REPOSITORIES[pack_id]
        assets_by_name = {asset["name"]: asset for asset in release["assets"]}
        licenses = release_license_files(pack_id, repository, release["tag_name"])
        command = by_id[pack_id]["command"]

        for target, asset_name in targets.items():
            upstream_asset = assets_by_name.get(asset_name)
            if upstream_asset is None:
                raise RuntimeError(
                    f"{repository}@{release['tag_name']} has no {asset_name}"
                )
            payload = request_bytes(upstream_asset["browser_download_url"])
            binary = upstream_binary(pack_id, asset_name, payload)
            is_windows = target.startswith("windows-")
            executable_name = command + (".exe" if is_windows else "")
            archive_format = "zip" if is_windows else "tar.gz"
            archive_name = f"forge-lsp-{pack_id}-{target}.{archive_format}"

            with tempfile.TemporaryDirectory(prefix="forge-lsp-pack-") as temp:
                staging = Path(temp)
                executable = staging / "bin" / executable_name
                executable.parent.mkdir(parents=True)
                executable.write_bytes(binary)
                executable.chmod(0o755 if not is_windows else 0o644)
                license_directory = staging / "licenses"
                license_directory.mkdir()
                for name, content in licenses.items():
                    (license_directory / name).write_bytes(content)
                output_path = out_dir / archive_name
                archive_payload(staging, output_path, archive_format)

            artifacts.append(
                {
                    "id": pack_id,
                    "target": target,
                    "serverVersion": release["tag_name"],
                    "archive": archive_name,
                    "entrypoint": f"bin/{executable_name}",
                }
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "build-index.json").write_text(
        json.dumps({"packs": artifacts}, indent=2) + "\n"
    )
    return artifacts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    artifacts = build(args.out_dir)
    print(f"Packaged {len(artifacts)} target artifacts into {args.out_dir}")


if __name__ == "__main__":
    main()
