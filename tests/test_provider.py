"""Offline checks with a minimal fake Picard provider API."""
import importlib.util
from enum import Enum
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class PluginConfig(dict):
    def register_option(self, key, default):
        self.setdefault(key, default)


class ProviderOptions:
    PARENT = "cover"

    def __init__(self, parent=None):
        pass


class ComboBox:
    def __init__(self, parent=None):
        self.items = []
        self.index = -1

    def addItem(self, label, value):
        self.items.append((label, value))

    def findData(self, value):
        return next((i for i, (_, v) in enumerate(self.items) if v == value), -1)

    def setCurrentIndex(self, index):
        self.index = index

    def currentData(self):
        return self.items[self.index][1] if self.index >= 0 else None


class Widget:
    def __init__(self, *args):
        pass

    def __getattr__(self, name):
        return lambda *args: None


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
api.ProviderOptions = ProviderOptions
qt = types.ModuleType("PyQt6.QtWidgets")
qt.QComboBox = ComboBox
qt.QFormLayout = qt.QLabel = qt.QVBoxLayout = Widget
spec = importlib.util.spec_from_file_location(
    "jpc_test_plugin", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
plugin = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"picard.plugin3.api": api, "PyQt6.QtWidgets": qt, spec.name: plugin}):
    spec.loader.exec_module(plugin)


class Tests(unittest.TestCase):
    def provider(self, barcode=None, found=False, width=None):
        provider = plugin.JPCProvider(types.SimpleNamespace(
            metadata={"barcode": barcode}, front_image_found=found))
        config = PluginConfig()
        if width is not None:
            config["image_width"] = width
        provider.api = types.SimpleNamespace(plugin_config=config)
        return provider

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
        config = PluginConfig()
        plugin.enable(types.SimpleNamespace(
            plugin_config=config, register_cover_art_provider=registered.append))
        self.assertEqual(registered, [plugin.JPCProvider])
        self.assertEqual(config["image_width"], 2400)
        self.assertEqual(plugin.JPCProvider.OPTIONS, plugin.JPCOptions)
        self.assertEqual(plugin.JPCOptions.PARENT, "cover")

    def test_selected_widths(self):
        for width in (600, 1200, 2400):
            with self.subTest(width=width):
                provider = self.provider("0710347134121", width=width)
                provider.queue_images()
                self.assertEqual(provider.queued[0].url,
                    f"https://media1.jpc.de/image/w{width}/front/0/0710347134121.jpg")

    def test_invalid_width_uses_default(self):
        for width in (0, 999, "600", True, [], None):
            with self.subTest(width=width):
                self.assertIn("/w2400/", plugin.cover_url("0710347134121", width))

    def test_options_load_and_save(self):
        page = plugin.JPCOptions()
        config = PluginConfig()
        page.api = types.SimpleNamespace(plugin_config=config)
        page.load()
        self.assertEqual(page.image_width.currentData(), 2400)
        page.image_width.setCurrentIndex(page.image_width.findData(600))
        page.save()
        self.assertEqual(config["image_width"], 600)
        config["image_width"] = 1200
        page.load()
        self.assertEqual(page.image_width.currentData(), 1200)
        config["image_width"] = "invalid"
        page.load()
        self.assertEqual(page.image_width.currentData(), 2400)


if __name__ == "__main__":
    unittest.main()
