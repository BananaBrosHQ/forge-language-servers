#!/usr/bin/env python3
"""Merge per-target build indexes and reject duplicate or unexpected entries."""

import argparse
import json
from pathlib import Path

try:
    from scripts.build_native_packs import TARGETS
except ModuleNotFoundError:  # `python scripts/merge_build_indexes.py` in CI.
    from build_native_packs import TARGETS


def merge(index_directory: Path) -> dict:
    artifacts = []
    seen = set()
    for target in TARGETS:
        path = index_directory / f"build-index-{target}.json"
        if not path.is_file():
            raise FileNotFoundError(f"Missing target build index: {path.name}")
        index = json.loads(path.read_text())
        for artifact in index.get("packs", []):
            if artifact.get("target") != target:
                raise ValueError(
                    f"{path.name} contains an unexpected target: {artifact.get('target')}"
                )
            key = (artifact.get("id"), target)
            if key in seen:
                raise ValueError(f"Duplicate target artifact: {key}")
            seen.add(key)
            artifacts.append(artifact)
    return {"packs": artifacts}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index-dir", type=Path, default=Path("dist"))
    parser.add_argument("--output", type=Path, default=Path("dist/build-index.json"))
    args = parser.parse_args()
    result = merge(args.index_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Merged {len(result['packs'])} target artifacts")


if __name__ == "__main__":
    main()
