"""Offline checks with a minimal fake Picard provider API."""
import importlib.util
import json
from collections import deque
from enum import Enum
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class PluginConfig:
    """Match Picard's ConfigSection mapping API, which has no dict.get()."""

    def __init__(self):
        self._defaults = {}
        self._values = {}

    def register_option(self, key, default):
        self._defaults[key] = default

    def __getitem__(self, key):
        if key not in self._defaults:
            return None
        return self._values.get(key, self._defaults[key])

    def __setitem__(self, key, value):
        self._values[key] = value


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

    def setEnabled(self, enabled):
        self.enabled = enabled

    def currentData(self):
        return self.items[self.index][1] if self.index >= 0 else None


class CheckBox:
    def __init__(self, *args):
        self.checked = False
        self.toggled = types.SimpleNamespace(connect=lambda callback: None)

    def setToolTip(self, text):
        self.tooltip = text

    def setChecked(self, value):
        self.checked = value

    def isChecked(self):
        return self.checked


class Widget:
    def __init__(self, *args):
        pass

    def __getattr__(self, name):
        return lambda *args: None


class IdentificationError(Exception):
    pass


JPEG_FORMAT = types.SimpleNamespace(mime="image/jpeg", extension=".jpg")


def fake_identify(data):
    if data.startswith(b"invalid"):
        raise IdentificationError("unrecognized image")
    width, height = (2400, 2170) if data.startswith(b"rectangle") else (2400, 2400)
    return types.SimpleNamespace(width=width, height=height, format_info=JPEG_FORMAT)


class CoverArtImage:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        if "data" in kwargs:
            info = fake_identify(kwargs["data"])
            self.width, self.height = info.width, info.height


class CoverArtProvider:
    class QueueState(Enum):
        FINISHED = 1
        WAIT = 2

    def __init__(self, coverart):
        self.coverart = coverart
        self.metadata = coverart.metadata
        self.queued = []
        self.finished = 0
        self.album = object()
        self.release = {}

    def enabled(self):
        return not self.coverart.front_image_found

    def next_in_queue(self):
        self.finished += 1

    def queue_put(self, image):
        self.queued.append(image)


api = types.ModuleType("picard.plugin3.api")
api.CoverArtImage = CoverArtImage
api.CoverArtProvider = CoverArtProvider
api.ProviderOptions = ProviderOptions
imageinfo = types.ModuleType("picard.util.imageinfo")
imageinfo.IdentificationError = IdentificationError
imageinfo.identify = fake_identify
qt = types.ModuleType("PyQt6.QtWidgets")
qt.QComboBox = ComboBox
qt.QCheckBox = CheckBox
callbacks = deque()
qtcore = types.ModuleType("PyQt6.QtCore")
qtcore.QTimer = types.SimpleNamespace(singleShot=lambda delay, callback: callbacks.append(callback))
qt.QFormLayout = qt.QLabel = qt.QVBoxLayout = Widget
spec = importlib.util.spec_from_file_location(
    "jpc_test_plugin", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
plugin = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"picard.plugin3.api": api, "PyQt6.QtWidgets": qt, "PyQt6.QtCore": qtcore, "picard.util.imageinfo": imageinfo, spec.name: plugin}):
    spec.loader.exec_module(plugin)

plugin.JPCOptions.api = types.SimpleNamespace(tr=lambda key, text, **kwargs: text.format(**kwargs))


class Tests(unittest.TestCase):
    def provider(self, barcode=None, found=False, width=None):
        provider = plugin.JPCProvider(types.SimpleNamespace(
            metadata={"barcode": barcode}, front_image_found=found))
        config = PluginConfig()
        config.register_option("image_width", 2400)
        if width is not None:
            config["image_width"] = width
        provider.api = types.SimpleNamespace(plugin_config=config)
        return provider

    def test_jpc_example(self):
        provider = self.provider("0710347134121")
        self.assertTrue(provider.enabled())
        self.assertEqual(provider.queue_images(), CoverArtProvider.QueueState.FINISHED)
        self.assertEqual(len(provider.queued), 3)
        image = provider.queued[0]
        self.assertEqual(image.url, "https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg")
        self.assertEqual(image.types, ["front"])
        self.assertTrue(image.is_front)
        self.assertFalse(image.support_types)

    def test_upc_padding(self):
        self.assertEqual(plugin.cover_urls("710347134121"), plugin.cover_urls("0710347134121"))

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
        filters = []
        config = PluginConfig()
        plugin.enable(types.SimpleNamespace(
            plugin_config=config, register_cover_art_provider=registered.append,
            register_cover_art_filter=filters.append))
        self.assertEqual(filters, [plugin.filter_jpc_image])
        self.assertFalse(config["square_only"])
        self.assertEqual(registered, [plugin.JPCProvider])
        self.assertEqual(config["image_width"], 2400)
        self.assertEqual(plugin.JPCProvider.OPTIONS, plugin.JPCOptions)
        self.assertEqual(plugin.JPCOptions.PARENT, "cover")

    def test_config_contract_and_saved_width_used_by_provider(self):
        config = PluginConfig()
        config.register_option("image_width", 2400)
        self.assertFalse(hasattr(config, "get"))
        page = plugin.JPCOptions()
        page.api = types.SimpleNamespace(plugin_config=config)
        page.load()
        page.image_width.setCurrentIndex(page.image_width.findData(1200))
        page.save()
        provider = self.provider("0710347134121")
        provider.api = page.api
        provider.queue_images()
        self.assertEqual([image.url for image in provider.queued], [
            "https://media1.jpc.de/image/w1200/front/0/0710347134121.jpg",
            "https://media1.jpc.de/image/w600/front/0/0710347134121.jpg",
        ])

    def test_selected_widths(self):
        for width, expected in ((600, [600]), (1200, [1200, 600]), (2400, [2400, 1200, 600])):
            with self.subTest(width=width):
                provider = self.provider("0710347134121", width=width)
                provider.queue_images()
                self.assertEqual([image.url for image in provider.queued], [
                    f"https://media1.jpc.de/image/w{size}/front/0/0710347134121.jpg"
                    for size in expected])
                self.assertTrue(all(not image.support_types and image.is_front
                                    and image.types == ["front"] for image in provider.queued))

    def test_fallback_queue_contract(self):
        # Model Picard 3.0.5's native queue condition: skip candidates from
        # sources without multiple types after accepting a front image.
        for available, expected in (({2400, 1200, 600}, [2400]),
                                    ({1200, 600}, [2400, 1200]),
                                    ({600}, [2400, 1200, 600]),
                                    (set(), [2400, 1200, 600])):
            with self.subTest(available=available):
                provider = self.provider("0710347134121", width=2400)
                provider.queue_images()
                attempted = []
                accepted = []
                for image in provider.queued:
                    if not image.support_types and provider.coverart.front_image_found:
                        continue
                    size = int(image.url.split("/w")[1].split("/")[0])
                    attempted.append(size)
                    if size in available:
                        accepted.append(size)
                        provider.coverart.front_image_found = image.is_front
                self.assertEqual(attempted, expected)
                self.assertEqual(accepted, [max(available)] if available else [])

    def test_invalid_width_uses_default(self):
        for width in (0, 999, "600", True, [], None):
            with self.subTest(width=width):
                self.assertIn("/w2400/", plugin.cover_urls("0710347134121", width)[0])

    def test_options_load_and_save(self):
        page = plugin.JPCOptions()
        config = PluginConfig()
        config.register_option("image_width", 2400)
        page.api = types.SimpleNamespace(plugin_config=config)
        page.load()
        self.assertEqual(page.image_width.currentData(), 2400)
        page.image_width.setCurrentIndex(page.image_width.findData(600))
        page.save()
        self.assertEqual(config["image_width"], 600)
        # Reopen the options dialog: Picard constructs a new options page.
        reopened = plugin.JPCOptions()
        reopened.api = types.SimpleNamespace(plugin_config=config)
        reopened.load()
        self.assertEqual(reopened.image_width.currentData(), 600)
        reopened.image_width.setCurrentIndex(reopened.image_width.findData(1200))
        reopened.save()
        self.assertEqual(config["image_width"], 1200)
        page.load()
        self.assertEqual(page.image_width.currentData(), 1200)
        config["image_width"] = "invalid"
        page.load()
        self.assertEqual(page.image_width.currentData(), 2400)

PRODUCT = {"@type":"Product","sku":12922508,"name":"Made In Germany I: Live","gtin":"0710347134121","category":"CD","image":"https://media1.jpc.de/image/w600/front/0/0710347134121.jpg","subjectOf":{"@type":"MusicAlbum","name":"Made In Germany I: Live","datePublished":"2026-12-04T09:46:48+01:00","byArtist":[{"name":"Strange Kind Of Women"}],"numTracks":9,"track":[{"name":"Purplebound","position":1},{"name":"Highway Star","position":2},{"name":"Perfect Strangers","position":3},{"name":"Strange Kind Of Woman","position":4},{"name":"Speed King","position":5},{"name":"Never Before","position":6},{"name":"Mistreated","position":7},{"name":"Black Night","position":8},{"name":"Into The Fire","position":9}]}}
PRODUCT_URL = "https://www.jpc.de/jpcng/poprock/detail/-/art/strange-kind-of-women-made-in-germany-i-live/hnum/12922508"


def product_html():
    return '<script type="application/ld+json">' + json.dumps(PRODUCT) + '</script><div>Label:</div><div>Ruf</div>'


class LookupTests(unittest.TestCase):
    def setUp(self):
        callbacks.clear()
        plugin._CACHE.clear()

    def wanted(self):
        return dict(artist="Strange Kind Of Women", title="Made In Germany I: Live",
                    format="cd", discs=1, year="2026", label="Ruf", catno="",
                    tracks=[t["name"] for t in PRODUCT["subjectOf"]["track"]],
                    track_count=9, barcode=None)

    def test_product_and_matching(self):
        candidate = plugin.parse_product(product_html(), PRODUCT_URL)
        self.assertEqual(candidate["barcode"], "0710347134121")
        self.assertIsNotNone(plugin.choose_candidate(self.wanted(), [candidate], "strict"))
        wrong = dict(candidate, format="vinyl")
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [wrong], "strict"))
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [wrong], "relaxed"))
        self.assertEqual(plugin.choose_candidate(self.wanted(), [wrong], "group"), wrong)
        ambiguous = dict(candidate, barcode="999")
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [candidate, ambiguous], "strict"))

    def test_search_links_and_variant_identity(self):
        html = f'<a href="{PRODUCT_URL}">CD</a><a href="{PRODUCT_URL}?foo=1">duplicate</a><a href="https://evil.example/hnum/42">wrong</a>'
        self.assertEqual(plugin.search_results(html), [PRODUCT_URL])
        self.assertIsNone(plugin.parse_product(product_html(), PRODUCT_URL.replace("12922508", "12922487")))

    def async_provider(self, barcode=None, relationship=False, search=False, responses=None, square_only=False):
        provider = Tests().provider(barcode)
        provider.metadata.update(albumartist="Strange Kind Of Women", album="Made In Germany I: Live",
                                 media="CD", date="2026", label="Ruf")
        provider.release = {"media": [{"format": "CD", "tracks": [{"title": t["name"]}
                             for t in PRODUCT["subjectOf"]["track"]]}], "date": "2026"}
        if relationship:
            provider.release["relations"] = [{"target-type": "url", "url": {"resource": PRODUCT_URL}}]
        config = provider.api.plugin_config
        for key, default in plugin.DEFAULTS.items():
            config.register_option(key, default)
        config["search_lookup"] = search
        config["square_only"] = square_only
        requests, active = [], set()
        responses = responses or {}
        def download_url(url, handler, priority):
            requests.append(url)
            data = responses.get(url)
            callbacks.append(lambda: handler(data, None, 0 if data else 1))
        def add_task(album, task, description, request_factory):
            active.add(task)
            request_factory()
        def complete_task(album, task):
            active.remove(task)
        provider.api = types.SimpleNamespace(plugin_config=config,
            web_service=types.SimpleNamespace(download_url=download_url),
            add_album_task=add_task, complete_album_task=complete_task,
            logger=types.SimpleNamespace(debug=lambda *a: None, error=lambda *a: None))
        self.assertTrue(provider.enabled())
        self.assertEqual(provider.queue_images(), CoverArtProvider.QueueState.WAIT)
        self.assertEqual(requests, [])
        while callbacks:
            callbacks.popleft()()
        self.assertEqual(provider.finished, 1)
        self.assertFalse(active)
        return provider, requests

    def test_no_barcode_relationship_lookup(self):
        image = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(relationship=True,
            responses={PRODUCT_URL: product_html().encode(), image: b"x" * 1500})
        self.assertEqual(requests, [PRODUCT_URL, image])
        self.assertEqual(provider.queued[0].url, image)

    def test_no_barcode_search_lookup(self):
        image = plugin.cover_urls("0710347134121")[0]
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(search=True,
            responses={query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
                       PRODUCT_URL: product_html().encode(), image: b"x" * 1500})
        self.assertEqual(requests, [query, PRODUCT_URL, image])
        self.assertEqual(provider.queued[0].url, image)

    def test_barcode_success_skips_search_and_relationship(self):
        image = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(barcode="0710347134121", relationship=True,
            search=True, responses={image: b"x" * 1500})
        self.assertEqual(requests, [image])
        self.assertEqual(len(provider.queued), 1)

    def test_failed_barcode_tries_relationship_then_search(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(barcode="0710347134121", relationship=True,
            search=True, responses={})
        self.assertEqual(requests, urls + [PRODUCT_URL, query])
        self.assertEqual(provider.queued, [])

    def test_lookup_settings_persist(self):
        config = PluginConfig()
        config.register_option("image_width", 2400)
        for key, default in plugin.DEFAULTS.items():
            config.register_option(key, default)
        page = plugin.JPCOptions()
        page.api = types.SimpleNamespace(plugin_config=config)
        page.load()
        self.assertTrue(page.search_lookup.isChecked())
        self.assertFalse(page.square_only.isChecked())
        page.square_only.setChecked(True)
        page.search_lookup.setChecked(False)
        page.matching.setCurrentIndex(page.matching.findData("group"))
        page.save()
        reopened = plugin.JPCOptions()
        reopened.api = page.api
        reopened.load()
        self.assertTrue(reopened.square_only.isChecked())
        self.assertFalse(reopened.search_lookup.isChecked())
        self.assertFalse(reopened.matching.enabled)
        self.assertEqual(reopened.matching.currentData(), "group")

    def test_square_only_rejects_rectangle_and_tries_next_size(self):
        urls = plugin.cover_urls("0710347134121")
        provider, requests = self.async_provider(barcode="0710347134121", search=True,
            square_only=True, responses={urls[0]: b"rectangle" * 200, urls[1]: b"x" * 1500})
        self.assertEqual(requests, urls[:2])
        self.assertEqual([image.url for image in provider.queued], [urls[1]])

    def test_rectangles_allowed_by_default(self):
        url = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(barcode="0710347134121", search=True,
            responses={url: b"rectangle" * 200})
        self.assertEqual(requests, [url])
        self.assertEqual(provider.queued[0].height, 2170)

    def test_square_only_exhaustion_continues_to_search(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(barcode="0710347134121", search=True,
            square_only=True, responses={url: b"rectangle" * 200 for url in urls})
        self.assertEqual(requests, urls + [query])
        self.assertEqual(provider.queued, [])

    def test_square_only_relationship_lookup(self):
        urls = plugin.cover_urls("0710347134121")
        provider, requests = self.async_provider(relationship=True, square_only=True,
            responses={PRODUCT_URL: product_html().encode(),
                       urls[0]: b"rectangle" * 200, urls[1]: b"x" * 1500})
        self.assertEqual(requests, [PRODUCT_URL] + urls[:2])
        self.assertEqual(provider.queued[0].url, urls[1])

    def test_square_only_search_lookup(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(search=True, square_only=True,
            responses={query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
                       PRODUCT_URL: product_html().encode(), urls[0]: b"rectangle" * 200,
                       urls[1]: b"x" * 1500})
        self.assertEqual(requests, [query, PRODUCT_URL] + urls[:2])
        self.assertEqual(provider.queued[0].url, urls[1])


class FilterTests(unittest.TestCase):
    def config_api(self, square_only=False):
        config = PluginConfig()
        config.register_option("square_only", False)
        config["square_only"] = square_only
        return types.SimpleNamespace(plugin_config=config, logger=types.SimpleNamespace(debug=lambda *a: None))

    def test_preloaded_image_missing_format_is_repaired(self):
        image = plugin.JPCCoverArtImage(data=b"x" * 1500)
        info = types.SimpleNamespace(width=2400, height=2400, format_info=None,
                                     mime="image/jpeg", extension=".jpg")
        self.assertTrue(plugin.filter_jpc_image(self.config_api(), image.data, info, None, image))
        self.assertIs(info.format_info, JPEG_FORMAT)
        self.assertEqual(info.mime, "image/jpeg")
        self.assertEqual(info.extension, ".jpg")

    def test_native_download_filter_rejects_rectangle_only_when_enabled(self):
        image = plugin.JPCCoverArtImage(url="https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg")
        info = types.SimpleNamespace(width=2400, height=2170, format_info=JPEG_FORMAT)
        self.assertFalse(plugin.filter_jpc_image(self.config_api(True), b"", info, None, image))
        self.assertTrue(plugin.filter_jpc_image(self.config_api(False), b"", info, None, image))
        self.assertIs(info.format_info, JPEG_FORMAT)
        info.height = 2400
        self.assertTrue(plugin.filter_jpc_image(self.config_api(True), b"", info, None, image))

    def test_filter_does_not_affect_other_providers(self):
        info = types.SimpleNamespace(width=2400, height=2170, format_info=None)
        self.assertTrue(plugin.filter_jpc_image(self.config_api(True), b"invalid", info, None, CoverArtImage()))
        self.assertIsNone(info.format_info)

    def test_missing_format_with_invalid_data_is_rejected(self):
        info = types.SimpleNamespace(width=600, height=600, format_info=None)
        self.assertFalse(plugin.filter_jpc_image(self.config_api(), b"invalid", info, None, plugin.JPCCoverArtImage()))


if __name__ == "__main__":
    unittest.main()
