"""Offline checks with a minimal fake Picard provider API."""
import importlib.util
from enum import Enum
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class CoverArtImage:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class CoverArtProvider:
    class QueueState(Enum):
        FINISHED = 1

    def __init__(self, coverart):
        self.coverart = coverart
        self.metadata = coverart.metadata
        self.queued = []

    def enabled(self):
        return not self.coverart.front_image_found

    def queue_put(self, image):
        self.queued.append(image)


api = types.ModuleType("picard.plugin3.api")
api.CoverArtImage = CoverArtImage
api.CoverArtProvider = CoverArtProvider
spec = importlib.util.spec_from_file_location(
    "jpc_test_plugin", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
plugin = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"picard.plugin3.api": api, spec.name: plugin}):
    spec.loader.exec_module(plugin)


class Tests(unittest.TestCase):
    def provider(self, barcode=None, found=False):
        return plugin.JPCProvider(types.SimpleNamespace(
            metadata={"barcode": barcode}, front_image_found=found))

    def test_jpc_example(self):
        provider = self.provider("0710347134121")
        self.assertTrue(provider.enabled())
        self.assertEqual(provider.queue_images(), CoverArtProvider.QueueState.FINISHED)
        self.assertEqual(len(provider.queued), 1)
        image = provider.queued[0]
        self.assertEqual(image.url, "https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg")
        self.assertEqual(image.types, ["front"])
        self.assertTrue(image.is_front)

    def test_upc_padding(self):
        self.assertEqual(plugin.cover_url("710347134121"), plugin.cover_url("0710347134121"))

    def test_invalid_missing(self):
        for barcode in (None, "", "0000000000000", "0710347134122", "abc", "12345678", 710347134121):
            with self.subTest(barcode=barcode):
                provider = self.provider(barcode)
                self.assertFalse(provider.enabled())
                provider.queue_images()
                self.assertEqual(provider.queued, [])

    def test_prior_front_cover(self):
        provider = self.provider("0710347134121", found=True)
        self.assertFalse(provider.enabled())
        provider.queue_images()
        self.assertEqual(provider.queued, [])

    def test_registration(self):
        registered = []
        plugin.enable(types.SimpleNamespace(register_cover_art_provider=registered.append))
        self.assertEqual(registered, [plugin.JPCProvider])


if __name__ == "__main__":
    unittest.main()
