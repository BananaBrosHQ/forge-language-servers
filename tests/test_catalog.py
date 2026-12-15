import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / "catalog.json").read_text())

    def test_catalog_declares_the_languages_forge_routes_to_lsp(self):
        packs = {pack["id"]: pack for pack in self.catalog["packs"]}
        self.assertEqual(
            set(packs),
            {
                "typescript", "json", "html", "css", "xml", "rust", "dart",
                "java", "python", "go", "c-cpp", "csharp", "php", "ruby",
                "kotlin", "swift", "sql", "yaml", "shellscript", "markdown",
                "dockerfile", "cmake", "makefile",
            },
        )
        self.assertEqual(
            set(packs["typescript"]["languageIds"]),
            {"javascript", "javascriptreact", "typescript", "typescriptreact"},
        )
        self.assertEqual(set(packs["c-cpp"]["languageIds"]), {"c", "cpp"})

    def test_each_pack_has_a_launch_contract_and_runtime_note(self):
        for pack in self.catalog["packs"]:
            with self.subTest(pack=pack["id"]):
                self.assertTrue(pack["command"])
                self.assertIsInstance(pack["args"], list)
                self.assertTrue(pack["languageIds"])
                self.assertTrue(pack["upstream"])
                self.assertTrue(pack["runtime"])

    def test_every_downloadable_pack_declares_its_server_license(self):
        for pack in self.catalog["packs"]:
            if pack["packagingStatus"] != "ready":
                continue
            with self.subTest(pack=pack["id"]):
                self.assertTrue(pack.get("license"), "ready pack needs license metadata")

    def test_pack_ids_and_language_ids_are_unique(self):
        packs = self.catalog["packs"]
        self.assertEqual(len({pack["id"] for pack in packs}), len(packs))
        seen = set()
        for pack in packs:
            for language_id in pack["languageIds"]:
                self.assertNotIn(language_id, seen)
                seen.add(language_id)

    def test_downloadable_pack_set_is_limited_to_complete_native_matrices(self):
        packs = {pack["id"]: pack for pack in self.catalog["packs"]}
        self.assertEqual(
            {pack_id for pack_id, pack in packs.items() if pack["packagingStatus"] == "ready"},
            {
                "rust", "markdown", "dockerfile", "cmake", "makefile",
                "typescript", "json", "html", "css", "xml", "java", "python", "yaml",
                "shellscript", "go", "sql", "php", "kotlin", "c-cpp", "csharp", "ruby",
            },
        )
        self.assertEqual(packs["dart"]["packagingStatus"], "external-toolchain")
        self.assertEqual(packs["swift"]["packagingStatus"], "external-toolchain")
        for pack_id in (
            "rust", "markdown", "dockerfile", "cmake", "makefile",
            "typescript", "json", "html", "css", "xml", "java", "python", "yaml",
            "shellscript", "go", "sql", "php", "kotlin", "c-cpp", "csharp", "ruby",
        ):
            with self.subTest(pack=pack_id):
                self.assertRegex(packs[pack_id]["upstreamVersion"], r"^[A-Za-z0-9.+_-]+$")

    def test_php_uses_a_redistributable_mit_server_and_all_target_matrix(self):
        php = next(pack for pack in self.catalog["packs"] if pack["id"] == "php")
        self.assertEqual(php["upstream"], "https://github.com/jorgsowa/php-lsp")
        self.assertEqual(php["license"], "MIT")
        self.assertEqual(php["packagingStatus"], "ready")
        self.assertEqual(php["upstreamVersion"], "v0.34.0")

    def test_csharp_uses_self_contained_server_for_every_desktop_target(self):
        csharp = next(pack for pack in self.catalog["packs"] if pack["id"] == "csharp")
        self.assertEqual(csharp["packagingStatus"], "ready")
        self.assertEqual(csharp["upstreamVersion"], "0.28.0")
        self.assertEqual(csharp["license"], "MIT")
        self.assertEqual(csharp["args"], [])
        self.assertIn("required", csharp["runtime"])

    def test_java_and_xml_use_pinned_servers_and_bundled_runtime(self):
        packs = {pack["id"]: pack for pack in self.catalog["packs"]}
        self.assertEqual(packs["java"]["upstreamVersion"], "1.64.0")
        self.assertEqual(packs["xml"]["upstreamVersion"], "0.31.2")
        self.assertEqual(packs["java"]["license"], "EPL-2.0")
        self.assertEqual(packs["xml"]["license"], "EPL-2.0")
        self.assertIn("Java 25", packs["java"]["runtime"])
        self.assertIn("Java 25", packs["xml"]["runtime"])

    def test_ruby_uses_pinned_ruby_lsp_gems_and_declares_external_ruby_runtime(self):
        ruby = next(pack for pack in self.catalog["packs"] if pack["id"] == "ruby")
        self.assertEqual(ruby["upstream"], "https://github.com/Shopify/ruby-lsp")
        self.assertEqual(ruby["upstreamVersion"], "0.26.11")
        self.assertEqual(ruby["license"], "MIT")
        self.assertEqual(ruby["packagingStatus"], "ready")
        self.assertIn("Ruby 3.4.x must be installed", ruby["runtime"])


if __name__ == "__main__":
    unittest.main()
