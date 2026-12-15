#!/usr/bin/env python3
"""Build the install manifest attached to a Forge language-pack release."""

import argparse
import hashlib
import json
import tarfile
import zipfile
from pathlib import Path

try:
    from scripts.build_native_packs import TARGETS, safe_relative_path
except ModuleNotFoundError:  # `python scripts/create_manifest.py` in CI.
    from build_native_packs import TARGETS, safe_relative_path


def validate_archive(path: Path, format_name: str, target: str, entrypoint: str) -> None:
    files: dict[str, int] = {}
    seen: set[str] = set()
    expanded_bytes = 0
    if format_name == "zip":
        with zipfile.ZipFile(path) as archive:
            for member in archive.infolist():
                normalized = member.filename.rstrip("/")
                safe_relative_path(normalized)
                if normalized in seen:
                    raise ValueError(f"Pack archive contains a duplicate path: {normalized}")
                seen.add(normalized)
                if member.is_dir():
                    continue
                mode = member.external_attr >> 16
                if mode & 0o170000 == 0o120000:
                    raise ValueError(f"Pack archive contains a symbolic link: {member.filename}")
                files[normalized] = mode
                expanded_bytes += member.file_size
    elif format_name == "tar.gz":
        with tarfile.open(path, "r:gz") as archive:
            for member in archive.getmembers():
                normalized = member.name.rstrip("/")
                safe_relative_path(normalized)
                if normalized in seen:
                    raise ValueError(f"Pack archive contains a duplicate path: {normalized}")
                seen.add(normalized)
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError(f"Pack archive has an unsupported entry: {member.name}")
                files[normalized] = member.mode
                expanded_bytes += member.size
    else:
        raise ValueError(f"Unsupported pack archive format: {format_name}")

    if expanded_bytes > 1024 * 1024 * 1024:
        raise ValueError("Pack archive exceeds the 1 GiB expanded size limit")
    if entrypoint not in files:
        raise ValueError(f"Pack archive is missing its entrypoint: {entrypoint}")
    if not any(name.startswith("licenses/") for name in files):
        raise ValueError("Pack archive is missing license files")
    if not target.startswith("windows-") and not files[entrypoint] & 0o111:
        raise ValueError(f"Pack entrypoint is not executable: {entrypoint}")


ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "BananaBrosHQ/forge-language-servers"


def build_manifest(
    repository: str,
    release_version: str,
    index_path: Path,
    asset_directory: Path,
) -> dict:
    catalog = json.loads((ROOT / "catalog.json").read_text())
    catalog_by_id = {pack["id"]: pack for pack in catalog["packs"]}
    index = json.loads(index_path.read_text())
    packs: dict[str, dict] = {}

    for artifact in index["packs"]:
        pack_id = artifact["id"]
        catalog_pack = catalog_by_id.get(pack_id)
        if catalog_pack is None:
            raise ValueError(f"Unknown pack in build index: {pack_id}")
        if catalog_pack.get("packagingStatus", "ready") != "ready":
            raise ValueError(f"Pack is blocked from redistribution: {pack_id}")
        if not catalog_pack.get("license"):
            raise ValueError(f"Pack has no reviewed license metadata: {pack_id}")
        expected_version = catalog_pack.get("upstreamVersion")
        if expected_version and artifact["serverVersion"] != expected_version:
            raise ValueError(
                f"Pack {pack_id} version mismatch: expected {expected_version}, "
                f"got {artifact['serverVersion']}"
            )
        target = artifact["target"]
        if target not in TARGETS:
            raise ValueError(f"Unsupported target in build index: {target}")
        if target in packs.get(pack_id, {}).get("assets", {}):
            raise ValueError(f"Duplicate target {target} for pack {pack_id}")

        filename = artifact["archive"]
        asset_path = asset_directory / filename
        if not asset_path.is_file():
            raise FileNotFoundError(asset_path)
        suffix = ".zip" if filename.endswith(".zip") else ".tar.gz"
        format_name = suffix.removeprefix(".")
        validate_archive(asset_path, format_name, target, artifact["entrypoint"])
        digest = hashlib.sha256(asset_path.read_bytes()).hexdigest()
        pack = packs.setdefault(
            pack_id,
            {
                "id": pack_id,
                "languageIds": catalog_pack["languageIds"],
                "command": catalog_pack["command"],
                "args": catalog_pack["args"],
                "upstream": catalog_pack["upstream"],
                "runtime": catalog_pack["runtime"],
                "license": catalog_pack["license"],
                "assets": {},
            },
        )
        pack["assets"][target] = {
            "serverVersion": artifact["serverVersion"],
            "url": (
                f"https://github.com/{repository}/releases/download/"
                f"v{release_version}/{filename}"
            ),
            "sha256": digest,
            "sizeBytes": asset_path.stat().st_size,
            "format": format_name,
            "entrypoint": artifact["entrypoint"],
        }

    for pack_id, pack in packs.items():
        missing = set(TARGETS) - set(pack["assets"])
        if missing:
            missing_list = ", ".join(sorted(missing))
            raise ValueError(
                f"Pack {pack_id} has an incomplete target matrix; missing: {missing_list}"
            )

    return {
        "schemaVersion": 1,
        "releaseVersion": release_version,
        "packs": sorted(packs.values(), key=lambda pack: pack["id"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-version", required=True)
    parser.add_argument("--index", type=Path, default=ROOT / "dist/build-index.json")
    parser.add_argument("--asset-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/manifest.json")
    parser.add_argument("--repository", default=REPOSITORY)
    args = parser.parse_args()
    manifest = build_manifest(
        repository=args.repository,
        release_version=args.release_version,
        index_path=args.index,
        asset_directory=args.asset_dir,
    )
    args.output.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote manifest for {len(manifest['packs'])} packs to {args.output}")


if __name__ == "__main__":
    main()
