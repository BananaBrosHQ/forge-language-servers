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

    def test_pack_ids_and_language_ids_are_unique(self):
        packs = self.catalog["packs"]
        self.assertEqual(len({pack["id"] for pack in packs}), len(packs))
        seen = set()
        for pack in packs:
            for language_id in pack["languageIds"]:
                self.assertNotIn(language_id, seen)
                seen.add(language_id)

    def test_php_server_is_not_published_until_redistribution_is_cleared(self):
        php = next(pack for pack in self.catalog["packs"] if pack["id"] == "php")
        self.assertEqual(php.get("packagingStatus"), "blocked-license-review")


if __name__ == "__main__":
    unittest.main()
