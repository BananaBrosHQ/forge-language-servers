import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_native_packs import ASSET_MAP, archive_payload, safe_relative_path
from scripts.create_manifest import build_manifest


class NativePackTests(unittest.TestCase):
    def test_rust_analyzer_has_native_assets_for_all_desktop_targets(self):
        self.assertEqual(
            set(ASSET_MAP["rust"]),
            {
                "linux-x64", "linux-arm64", "macos-x64", "macos-arm64",
                "windows-x64", "windows-arm64",
            },
        )

    def test_marksman_uses_its_universal_macos_binary_and_declares_gaps(self):
        self.assertEqual(ASSET_MAP["markdown"]["macos-x64"], "marksman-macos")
        self.assertEqual(ASSET_MAP["markdown"]["macos-arm64"], "marksman-macos")
        self.assertNotIn("windows-arm64", ASSET_MAP["markdown"])

    def test_archive_paths_reject_absolute_and_parent_traversal(self):
        for path in ("/etc/passwd", "../escape", "bin/../../escape", "C:\\Windows\\x"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative_path(path)

    def test_pack_archives_keep_the_command_and_license_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            command = root / "bin" / "rust-analyzer"
            license_file = root / "licenses" / "LICENSE-MIT"
            command.parent.mkdir(parents=True)
            license_file.parent.mkdir(parents=True)
            command.write_bytes(b"binary")
            license_file.write_text("MIT")
            command.chmod(0o755)

            archive_path = Path(temp) / "pack.tar.gz"
            archive_payload(root, archive_path, "tar.gz")

            import tarfile

            with tarfile.open(archive_path, "r:gz") as archive:
                self.assertEqual(
                    set(archive.getnames()),
                    {"bin/rust-analyzer", "licenses/LICENSE-MIT"},
                )
                self.assertTrue(archive.getmember("bin/rust-analyzer").mode & 0o111)

    def test_manifest_includes_available_assets_and_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            asset = Path(temp) / "forge-lsp-rust-linux-x64.tar.gz"
            asset.write_bytes(b"verified test pack")
            index = {
                "packs": [
                    {
                        "id": "rust",
                        "target": "linux-x64",
                        "serverVersion": "2026-12-14",
                        "archive": asset.name,
                        "entrypoint": "bin/rust-analyzer",
                    }
                ]
            }
            (Path(temp) / "index.json").write_text(json.dumps(index))

            manifest = build_manifest(
                repository="BananaBrosHQ/forge-language-servers",
                release_version="0.1.0",
                index_path=Path(temp) / "index.json",
                asset_directory=Path(temp),
            )

            rust = next(pack for pack in manifest["packs"] if pack["id"] == "rust")
            self.assertEqual(rust["assets"]["linux-x64"]["entrypoint"], "bin/rust-analyzer")
            self.assertEqual(
                rust["assets"]["linux-x64"]["url"],
                "https://github.com/BananaBrosHQ/forge-language-servers/releases/download/v0.1.0/forge-lsp-rust-linux-x64.tar.gz",
            )
            self.assertEqual(len(rust["assets"]["linux-x64"]["sha256"]), 64)
            self.assertEqual(rust["license"], "MIT OR Apache-2.0")
            self.assertNotIn("php", {pack["id"] for pack in manifest["packs"]})


if __name__ == "__main__":
    unittest.main()
