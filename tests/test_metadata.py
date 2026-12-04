"""Check plugin manifest and UI translation coverage without Picard."""

import ast
from pathlib import Path
import tomllib
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]


class MetadataTests(unittest.TestCase):
    def test_manifest_identity_and_license(self):
        manifest = tomllib.loads((ROOT / "MANIFEST.toml").read_text(encoding="utf-8"))
        self.assertEqual(uuid.UUID(manifest["uuid"]).version, 4)
        self.assertEqual(manifest["api"], ["3.0"])
        self.assertEqual(manifest["license"], "GPL-2.0-or-later")
        self.assertTrue(manifest["authors"])
        self.assertTrue(manifest["maintainers"])
        self.assertTrue((ROOT / "LICENSE").is_file())
        self.assertIn("de", manifest["description_i18n"])

    def test_locale_keys_and_source_text(self):
        tree = ast.parse((ROOT / "options.py").read_text(encoding="utf-8"))
        # Picard also translates the provider title using its literal TITLE as key.
        expected = {"JPC": "JPC"}
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "tr"
            ):
                key, source = (ast.literal_eval(arg) for arg in node.args[:2])
                expected[key] = source
        self.assertTrue(expected)
        en = tomllib.loads((ROOT / "locale/en.toml").read_text(encoding="utf-8"))
        de = tomllib.loads((ROOT / "locale/de.toml").read_text(encoding="utf-8"))
        self.assertEqual(en, expected)
        self.assertEqual(set(de), set(en))
        self.assertTrue(all(isinstance(value, str) and value for value in de.values()))
