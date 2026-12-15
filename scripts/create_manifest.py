#!/usr/bin/env python3
"""Build the install manifest attached to a Forge language-pack release."""

import argparse
import hashlib
import json
from pathlib import Path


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
        target = artifact["target"]
        if target in packs.get(pack_id, {}).get("assets", {}):
            raise ValueError(f"Duplicate target {target} for pack {pack_id}")

        filename = artifact["archive"]
        asset_path = asset_directory / filename
        if not asset_path.is_file():
            raise FileNotFoundError(asset_path)
        digest = hashlib.sha256(asset_path.read_bytes()).hexdigest()
        suffix = ".zip" if filename.endswith(".zip") else ".tar.gz"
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
            "format": suffix.removeprefix("."),
            "entrypoint": artifact["entrypoint"],
        }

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
