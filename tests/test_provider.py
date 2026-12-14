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

    def setEnabled(self, enabled):
        self.enabled = enabled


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
    if data.startswith(b"tiny"):
        width = height = 50
    if data.startswith(b"huge"):
        width = height = 10000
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
        self.album = types.SimpleNamespace(id="test-album")
        self.album.tagger = types.SimpleNamespace(albums={self.album.id: self.album})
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
timers = []


class Timer:
    @staticmethod
    def singleShot(delay, callback):
        callbacks.append(callback)

    def __init__(self):
        self.active = False
        self.timeout = types.SimpleNamespace(connect=self.connect)

    def connect(self, callback):
        self.callback = callback

    def setInterval(self, delay):
        self.interval = delay

    def start(self):
        self.active = True
        timers.append(self)

    def stop(self):
        self.active = False

    def deleteLater(self):
        pass


qtcore.QTimer = Timer
qtnetwork = types.ModuleType("PyQt6.QtNetwork")
qtnetwork.QNetworkReply = types.SimpleNamespace(
    NetworkError=types.SimpleNamespace(OperationCanceledError=5)
)
qt.QFormLayout = qt.QLabel = qt.QVBoxLayout = Widget
spec = importlib.util.spec_from_file_location(
    "jpc_test_plugin", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
plugin = importlib.util.module_from_spec(spec)
with patch.dict(
    sys.modules,
    {
        "picard.plugin3.api": api,
        "PyQt6.QtWidgets": qt,
        "PyQt6.QtCore": qtcore,
        "PyQt6.QtNetwork": qtnetwork,
        "picard.util.imageinfo": imageinfo,
        spec.name: plugin,
    },
):
    spec.loader.exec_module(plugin)

plugin.JPCOptions.api = types.SimpleNamespace(
    tr=lambda key, text, **kwargs: text.format(**kwargs)
)


def drain_callbacks():
    while callbacks:
        callbacks.popleft()()


def attach_network(provider, responses=None):
    """Simulate Picard queued requests and registered album tasks."""
    requests, active, pending = [], set(), []
    responses = responses or {}

    def download_url(url, handler, priority):
        requests.append(url)
        request = types.SimpleNamespace(aborted=False, handler=handler)
        pending.append(request)
        if url in responses and responses[url] is None:
            return request  # Simulate a request whose callback is never invoked.
        data = responses.get(url)
        status = 200 if data else 404
        if isinstance(data, tuple):
            status, data = data
        callbacks.append(
            lambda: handler(
                data, types.SimpleNamespace(status=status), 0 if status == 200 else 1
            )
        )
        return request

    def add_task(album, task, description, request_factory):
        active.add(task)
        request_factory()

    def complete_task(album, task):
        active.discard(task)

    provider.api = types.SimpleNamespace(
        plugin_config=provider.api.plugin_config,
        web_service=types.SimpleNamespace(
            download_url=download_url,
            http_response_code=lambda reply: reply.status,
            abort_task=lambda request: setattr(request, "aborted", True),
        ),
        add_album_task=add_task,
        complete_album_task=complete_task,
        logger=types.SimpleNamespace(debug=lambda *a: None, error=lambda *a: None),
    )
    return requests, active, pending


class Tests(unittest.TestCase):
    def setUp(self):
        callbacks.clear()
        timers.clear()
        plugin._CACHE.clear()
        plugin._COOLDOWN_UNTIL = 0

    def provider(self, barcode=None, found=False, width=None):
        provider = plugin.JPCProvider(
            types.SimpleNamespace(
                metadata={"barcode": barcode}, front_image_found=found
            )
        )
        config = PluginConfig()
        config.register_option("image_width", 2400)
        if width is not None:
            config["image_width"] = width
        provider.api = types.SimpleNamespace(plugin_config=config)
        return provider

    def test_jpc_example(self):
        provider = self.provider("0710347134121")
        self.assertTrue(provider.enabled())
        url = plugin.cover_urls("0710347134121")[0]
        requests, active, _ = attach_network(provider, {url: b"x" * 1500})
        self.assertEqual(provider.queue_images(), CoverArtProvider.QueueState.WAIT)
        drain_callbacks()
        self.assertEqual(requests, [url])
        self.assertFalse(active)
        self.assertEqual(len(provider.queued), 1)
        image = provider.queued[0]
        self.assertEqual(
            image.url, "https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg"
        )
        self.assertEqual(image.types, ["front"])
        self.assertTrue(image.is_front)
        self.assertFalse(image.support_types)

    def test_upc_padding(self):
        self.assertEqual(
            plugin.cover_urls("710347134121"), plugin.cover_urls("0710347134121")
        )

    def test_invalid_missing(self):
        for barcode in (
            None,
            "",
            "0000000000000",
            "0710347134122",
            "abc",
            "12345678",
            710347134121,
        ):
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
        plugin.enable(
            types.SimpleNamespace(
                plugin_config=config,
                register_cover_art_provider=registered.append,
                register_cover_art_filter=filters.append,
                register_album_post_removal_processor=lambda callback: None,
            )
        )
        self.assertEqual(filters, [plugin.filter_jpc_image])
        self.assertFalse(config["square_only"])
        self.assertFalse(config["ignore_artist_genre_suffix"])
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
        requests, _, _ = attach_network(provider)
        provider.queue_images()
        drain_callbacks()
        self.assertEqual(
            requests,
            [
                "https://media1.jpc.de/image/w1200/front/0/0710347134121.jpg",
                "https://media1.jpc.de/image/w600/front/0/0710347134121.jpg",
            ],
        )

    def test_selected_widths(self):
        for width, expected in (
            (600, [600]),
            (1200, [1200, 600]),
            (2400, [2400, 1200, 600]),
        ):
            with self.subTest(width=width):
                provider = self.provider("0710347134121", width=width)
                requests, _, _ = attach_network(provider)
                provider.queue_images()
                drain_callbacks()
                self.assertEqual(
                    requests,
                    [
                        f"https://media1.jpc.de/image/w{size}/front/0/0710347134121.jpg"
                        for size in expected
                    ],
                )
                self.assertEqual(provider.queued, [])

    def test_fallback_queue_contract(self):
        for available, expected in (
            ({2400, 1200, 600}, [2400]),
            ({1200, 600}, [2400, 1200]),
            ({600}, [2400, 1200, 600]),
            (set(), [2400, 1200, 600]),
        ):
            with self.subTest(available=available):
                provider = self.provider("0710347134121", width=2400)

                def url(size):
                    return (
                        f"https://media1.jpc.de/image/w{size}/front/0/0710347134121.jpg"
                    )

                requests, active, _ = attach_network(
                    provider, {url(size): b"x" * 1500 for size in available}
                )
                provider.queue_images()
                drain_callbacks()
                self.assertEqual(requests, [url(size) for size in expected])
                self.assertEqual(
                    [image.url for image in provider.queued],
                    [url(max(available))] if available else [],
                )
                self.assertFalse(active)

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


PRODUCT = {
    "@type": "Product",
    "sku": 12922508,
    "name": "Made In Germany I: Live",
    "gtin": "0710347134121",
    "category": "CD",
    "image": "https://media1.jpc.de/image/w600/front/0/0710347134121.jpg",
    "subjectOf": {
        "@type": "MusicAlbum",
        "name": "Made In Germany I: Live",
        "datePublished": "2026-12-04T09:46:48+01:00",
        "byArtist": [{"name": "Strange Kind Of Women"}],
        "numTracks": 9,
        "track": [
            {"name": "Purplebound", "position": 1},
            {"name": "Highway Star", "position": 2},
            {"name": "Perfect Strangers", "position": 3},
            {"name": "Strange Kind Of Woman", "position": 4},
            {"name": "Speed King", "position": 5},
            {"name": "Never Before", "position": 6},
            {"name": "Mistreated", "position": 7},
            {"name": "Black Night", "position": 8},
            {"name": "Into The Fire", "position": 9},
        ],
    },
}
PRODUCT_URL = "https://www.jpc.de/jpcng/poprock/detail/-/art/strange-kind-of-women-made-in-germany-i-live/hnum/12922508"


def product_html():
    return (
        '<script type="application/ld+json">'
        + json.dumps(PRODUCT)
        + "</script><div>Label:</div><div>Ruf</div><div>Erscheinungstermin:</div><div>4.12.2026</div>"
    )


class LookupTests(unittest.TestCase):
    def setUp(self):
        callbacks.clear()
        timers.clear()
        plugin._CACHE.clear()
        plugin._COOLDOWN_UNTIL = 0

    def wanted(self):
        return dict(
            artist="Strange Kind Of Women",
            title="Made In Germany I: Live",
            format="cd",
            discs=1,
            year="2026",
            label="Ruf",
            catno="",
            tracks=[t["name"] for t in PRODUCT["subjectOf"]["track"]],
            track_count=9,
            barcode=None,
        )

    def test_product_and_matching(self):
        candidate = plugin.parse_product(product_html(), PRODUCT_URL)
        self.assertEqual(candidate["barcode"], "0710347134121")
        self.assertIsNotNone(
            plugin.choose_candidate(self.wanted(), [candidate], "strict")
        )
        wrong = dict(candidate, format="vinyl")
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [wrong], "strict"))
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [wrong], "relaxed"))
        self.assertEqual(
            plugin.choose_candidate(self.wanted(), [wrong], "group"), wrong
        )
        ambiguous = dict(candidate, barcode="999")
        self.assertIsNone(
            plugin.choose_candidate(self.wanted(), [candidate, ambiguous], "strict")
        )

    def test_search_links_and_variant_identity(self):
        html = f'<a href="{PRODUCT_URL}">CD</a><a href="{PRODUCT_URL}?foo=1">duplicate</a><a href="https://evil.example/hnum/42">wrong</a>'
        self.assertEqual(plugin.search_results(html), [PRODUCT_URL])
        self.assertIsNone(
            plugin.parse_product(
                product_html(), PRODUCT_URL.replace("12922508", "12922487")
            )
        )

    def async_provider(
        self,
        barcode=None,
        relationship=False,
        search=False,
        responses=None,
        square_only=False,
        ignore_artist_genre_suffix=False,
    ):
        provider = Tests().provider(barcode)
        provider.metadata.update(
            albumartist="Strange Kind Of Women",
            album="Made In Germany I: Live",
            media="CD",
            date="2026",
            label="Ruf",
        )
        provider.release = {
            "media": [
                {
                    "format": "CD",
                    "tracks": [
                        {"title": t["name"]} for t in PRODUCT["subjectOf"]["track"]
                    ],
                }
            ],
            "date": "2026",
        }
        if relationship:
            provider.release["relations"] = [
                {"target-type": "url", "url": {"resource": PRODUCT_URL}}
            ]
        config = provider.api.plugin_config
        for key, default in plugin.DEFAULTS.items():
            config.register_option(key, default)
        config["search_lookup"] = search
        config["square_only"] = square_only
        config["ignore_artist_genre_suffix"] = ignore_artist_genre_suffix
        requests, active, _ = attach_network(provider, responses)
        self.assertTrue(provider.enabled())
        self.assertEqual(provider.queue_images(), CoverArtProvider.QueueState.WAIT)
        self.assertEqual(requests, [])
        drain_callbacks()
        self.assertEqual(provider.finished, 1)
        self.assertFalse(active)
        return provider, requests

    def test_no_barcode_relationship_lookup(self):
        image = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(
            relationship=True,
            responses={PRODUCT_URL: product_html().encode(), image: b"x" * 1500},
        )
        self.assertEqual(requests, [PRODUCT_URL, image])
        self.assertEqual(provider.queued[0].url, image)

    def test_no_barcode_search_lookup(self):
        image = plugin.cover_urls("0710347134121")[0]
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(
            search=True,
            responses={
                query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
                PRODUCT_URL: product_html().encode(),
                image: b"x" * 1500,
            },
        )
        self.assertEqual(requests, [query, PRODUCT_URL, image])
        self.assertEqual(provider.queued[0].url, image)

    def test_barcode_success_skips_search_and_relationship(self):
        image = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(
            barcode="0710347134121",
            relationship=True,
            search=True,
            responses={image: b"x" * 1500},
        )
        self.assertEqual(requests, [image])
        self.assertEqual(len(provider.queued), 1)

    def test_failed_barcode_tries_relationship_then_search(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(
            barcode="0710347134121", relationship=True, search=True, responses={}
        )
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
        self.assertFalse(page.ignore_artist_genre_suffix.isChecked())
        page.ignore_artist_genre_suffix.setChecked(True)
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
        self.assertTrue(reopened.ignore_artist_genre_suffix.isChecked())
        self.assertFalse(reopened.ignore_artist_genre_suffix.enabled)
        self.assertEqual(reopened.matching.currentData(), "group")

    def test_square_only_rejects_rectangle_without_trying_smaller_sizes(self):
        urls = plugin.cover_urls("0710347134121")
        provider, requests = self.async_provider(
            barcode="0710347134121",
            search=True,
            square_only=True,
            responses={urls[0]: b"rectangle" * 200, urls[1]: b"x" * 1500},
        )
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        self.assertEqual(requests, [urls[0], query])
        self.assertEqual(provider.queued, [])

    def test_rectangles_allowed_by_default(self):
        url = plugin.cover_urls("0710347134121")[0]
        provider, requests = self.async_provider(
            barcode="0710347134121", search=True, responses={url: b"rectangle" * 200}
        )
        self.assertEqual(requests, [url])
        self.assertEqual(provider.queued[0].height, 2170)

    def test_square_only_exhaustion_continues_to_search(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(
            barcode="0710347134121",
            search=True,
            square_only=True,
            responses={url: b"rectangle" * 200 for url in urls},
        )
        self.assertEqual(requests, [urls[0], query])
        self.assertEqual(provider.queued, [])

    def test_square_only_relationship_lookup(self):
        urls = plugin.cover_urls("0710347134121")
        provider, requests = self.async_provider(
            relationship=True,
            square_only=True,
            responses={
                PRODUCT_URL: product_html().encode(),
                urls[0]: b"rectangle" * 200,
                urls[1]: b"x" * 1500,
            },
        )
        self.assertEqual(requests, [PRODUCT_URL, urls[0]])
        self.assertEqual(provider.queued, [])

    def test_square_only_search_lookup(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(
            search=True,
            square_only=True,
            responses={
                query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
                PRODUCT_URL: product_html().encode(),
                urls[0]: b"rectangle" * 200,
                urls[1]: b"x" * 1500,
            },
        )
        self.assertEqual(requests, [query, PRODUCT_URL, urls[0]])
        self.assertEqual(provider.queued, [])

    def test_square_rejection_not_retried_by_other_methods(self):
        urls = plugin.cover_urls("0710347134121")
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        provider, requests = self.async_provider(
            barcode="0710347134121",
            relationship=True,
            search=True,
            square_only=True,
            responses={
                urls[0]: b"rectangle" * 200,
                urls[1]: b"x" * 1500,
                PRODUCT_URL: product_html().encode(),
                query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
            },
        )
        self.assertEqual(requests, [urls[0], PRODUCT_URL, query])
        self.assertEqual(provider.queued, [])

    def test_square_filter_still_falls_back_on_missing_image(self):
        urls = plugin.cover_urls("0710347134121")
        provider, requests = self.async_provider(
            barcode="0710347134121",
            square_only=True,
            responses={urls[1]: b"x" * 1500},
        )
        self.assertEqual(requests, urls[:2])
        self.assertEqual(provider.queued[0].url, urls[1])

    def test_likely_product_links_prioritized_before_limit(self):
        unrelated = [
            f"https://www.jpc.de/poprock/detail/-/art/other-record/hnum/{i}"
            for i in range(1, 8)
        ]
        html = "".join(
            f'<a href="{url}">Product</a>' for url in unrelated + [PRODUCT_URL]
        )
        self.assertEqual(
            plugin.search_results(
                html, "Strange Kind Of Women", "Made In Germany I: Live"
            ),
            [PRODUCT_URL] + unrelated[:5],
        )
        self.assertEqual(plugin.search_results(html, "Unknown", "Title"), unrelated[:6])

    def test_book_links_do_not_consume_product_budget(self):
        books = [
            f"https://www.jpc.de/jpcng/books/detail/-/art/book/hnum/{i}"
            for i in range(1, 8)
        ]
        short_book = "https://www.jpc.de/books/detail/-/art/book/hnum/99"
        html = "".join(
            f'<a href="{url}">Product</a>' for url in books + [short_book, PRODUCT_URL]
        )
        self.assertEqual(plugin.search_results(html), [PRODUCT_URL])

    def test_music_categories_rank_ahead_of_unknown_and_movie(self):
        urls = [
            "/jpcng/movie/detail/-/art/film/hnum/1",
            "/other/detail/-/art/unknown/hnum/2",
            "/jpcng/classic/detail/-/art/music/hnum/3",
            "/jazz/detail/-/art/music/hnum/4",
            "/poprock/detail/-/art/music/hnum/5",
        ]
        html = "".join(f'<a href="{url}">Product</a>' for url in urls)
        expected = [urls[i] for i in (2, 3, 4, 1, 0)]
        self.assertEqual(
            plugin.search_results(html), ["https://www.jpc.de" + u for u in expected]
        )

    def test_relevant_movie_link_retained(self):
        movie = PRODUCT_URL.replace("/poprock/", "/movie/")
        other = "/jpcng/poprock/detail/-/art/other-record/hnum/1"
        html = f'<a href="{other}">Other</a><a href="{movie}">Music DVD</a>'
        self.assertEqual(
            plugin.search_results(
                html, "Strange Kind Of Women", "Made In Germany I: Live"
            ),
            [movie, "https://www.jpc.de" + other],
        )

    def test_book_only_search_skips_product_requests(self):
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        html = '<a href="/jpcng/books/detail/-/art/book/hnum/1">Book</a>'
        provider, requests = self.async_provider(
            search=True, responses={query: html.encode()}
        )
        self.assertEqual(requests, [query])
        self.assertEqual(provider.queued, [])

    def test_relationship_lookup_is_not_filtered_by_search_category(self):
        url = PRODUCT_URL.replace("/poprock/", "/books/")
        release = {"relations": [{"target-type": "url", "url": {"resource": url}}]}
        self.assertEqual(plugin.relationship_urls(release), [url])

    def test_matching_diagnostics_and_mode_differences(self):
        candidate = plugin.parse_product(product_html(), PRODUCT_URL)
        logs = []

        def debug(*args):
            logs.append(args[0] % args[1:])

        wanted = dict(self.wanted(), year="2025")
        self.assertIsNone(plugin.choose_candidate(wanted, [candidate], "strict", debug))
        self.assertIn("edition conflicts: year", logs[-1])
        self.assertEqual(
            plugin.choose_candidate(wanted, [candidate], "relaxed", debug), candidate
        )
        self.assertIn("year=conflict", logs[-1])
        digital = dict(self.wanted(), format="digital")
        self.assertIsNone(
            plugin.choose_candidate(digital, [candidate], "strict", debug)
        )
        self.assertIn("media format conflict", logs[-1])
        self.assertEqual(
            plugin.choose_candidate(digital, [candidate], "group", debug), candidate
        )
        self.assertIn("artist and title match", logs[-1])

    def test_artist_genre_suffix_requires_opt_in(self):
        wanted = dict(self.wanted(), artist="Hour Glass", title="Power of Love")
        candidate = dict(
            self.wanted(),
            artist="Hour Glass (R&B)",
            title="Power Of Love",
            barcode="0821229000158",
        )
        for mode in ("strict", "relaxed", "group"):
            with self.subTest(mode=mode):
                self.assertIsNone(plugin.choose_candidate(wanted, [candidate], mode))
                self.assertEqual(
                    plugin.choose_candidate(
                        wanted, [candidate], mode, ignore_artist_genre_suffix=True
                    ),
                    candidate,
                )

    def test_artist_genre_suffix_is_conservative(self):
        for artist in (
            "Hour Glass (Jazz)",
            "Hour Glass (ROCK)",
            "Hour Glass (R & B)",
        ):
            candidate = dict(self.wanted(), artist=artist, barcode="0821229000158")
            self.assertEqual(
                plugin.choose_candidate(
                    dict(self.wanted(), artist="Hour Glass"),
                    [candidate],
                    "group",
                    ignore_artist_genre_suffix=True,
                ),
                candidate,
            )
        for wanted_name, artist in (
            ("Hour Glass", "Hour Glass (UK)"),
            ("Hour Glass", "Hour Glass (R&B) (Jazz)"),
            ("Hour Glass", "Hour Glass (R&B) Band"),
            ("Hour Glass (Jazz)", "Hour Glass (R&B)"),
            ("Hour Glass (R&B)", "Hour Glass"),
            ("The Noise Conspiracy", "The (International) Noise Conspiracy"),
            ("Sunn", "Sunn O)))"),
            ("", " (Jazz)"),
        ):
            with self.subTest(artist=artist):
                self.assertIsNone(
                    plugin.choose_candidate(
                        dict(self.wanted(), artist=wanted_name),
                        [dict(self.wanted(), artist=artist)],
                        "group",
                        ignore_artist_genre_suffix=True,
                    )
                )
        candidate = dict(
            self.wanted(),
            artist="The (International) Noise Conspiracy",
            barcode="0710347134121",
        )
        self.assertEqual(
            plugin.choose_candidate(
                candidate, [candidate], "group", ignore_artist_genre_suffix=True
            ),
            candidate,
        )

    def test_artist_genre_suffix_preserves_other_matching_checks(self):
        wanted = dict(self.wanted(), artist="Hour Glass", barcode="0710347134121")
        candidate = dict(wanted, artist="Hour Glass (R&B)")
        for mode in ("strict", "relaxed"):
            for conflict in ({"barcode": "0821229000158"}, {"format": "vinyl"}):
                self.assertIsNone(
                    plugin.choose_candidate(
                        wanted,
                        [dict(candidate, **conflict)],
                        mode,
                        ignore_artist_genre_suffix=True,
                    )
                )
        self.assertIsNone(
            plugin.choose_candidate(
                wanted,
                [dict(candidate, year="1968")],
                "strict",
                ignore_artist_genre_suffix=True,
            )
        )
        self.assertIsNone(
            plugin.choose_candidate(
                wanted,
                [dict(candidate, title="Different album")],
                "group",
                ignore_artist_genre_suffix=True,
            )
        )

    def test_artist_genre_suffix_provider_search_and_diagnostics(self):
        image = plugin.cover_urls("0710347134121")[0]
        query = plugin.search_url("Strange Kind Of Women", "Made In Germany I: Live")
        html = product_html().replace(
            '"Strange Kind Of Women"', '"Strange Kind Of Women (Rock)"'
        )
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                plugin._CACHE.clear()
                provider, requests = self.async_provider(
                    search=True,
                    ignore_artist_genre_suffix=enabled,
                    responses={
                        query: f'<a href="{PRODUCT_URL}">CD</a>'.encode(),
                        PRODUCT_URL: html.encode(),
                        image: b"x" * 1500,
                    },
                )
                self.assertEqual(
                    requests, [query, PRODUCT_URL] + ([image] if enabled else [])
                )
                self.assertEqual(len(provider.queued), int(enabled))
        logs = []
        candidate = dict(
            self.wanted(), artist="Hour Glass (R&B)", barcode="0710347134121"
        )
        wanted = dict(self.wanted(), artist="Hour Glass")

        def debug(*args):
            logs.append(args[0] % args[1:])

        plugin.choose_candidate(wanted, [candidate], "group", debug)
        self.assertIn("Hour Glass (R&B)", logs[-1])
        plugin.choose_candidate(
            wanted, [candidate], "group", debug, ignore_artist_genre_suffix=True
        )
        self.assertTrue(any("artist matched after ignoring" in log for log in logs))

    def test_search_url_uses_jpc_path(self):
        self.assertEqual(
            plugin.search_url("Yann Tiersen", "Eusa"),
            "https://www.jpc.de/s/yann+tiersen+eusa",
        )

    def test_unknown_disc_count_and_page_timestamp_are_not_edition_evidence(self):
        product = plugin.parse_product(
            product_html().replace(
                "<div>Erscheinungstermin:</div><div>4.12.2026</div>", ""
            ),
            PRODUCT_URL,
        )
        self.assertIsNone(product["discs"])
        self.assertEqual(product["year"], "")
        self.assertIsNone(
            plugin.choose_candidate(dict(self.wanted(), label=""), [product], "strict")
        )

    def test_duplicate_sku_does_not_consume_search_slots(self):
        other = PRODUCT_URL.replace("12922508", "12922487")
        duplicate = PRODUCT_URL.replace(
            "strange-kind-of-women-made-in-germany-i-live", "different-slug"
        )
        html = f'<a href="{PRODUCT_URL}">CD</a><a href="{duplicate}">Same CD</a><a href="{other}">LP</a>'
        self.assertEqual(plugin.search_results(html), [PRODUCT_URL, other])

    def test_unsafe_product_paths_are_rejected(self):
        for path in (
            r"/poprock/detail\other/hnum/123",
            "/poprock/%2e%2e/hnum/123",
            "/poprock/%2fother/hnum/123",
            "/poprock/%5cother/hnum/123",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    plugin.search_results(f'<a href="{path}">Invalid</a>'), []
                )

    def test_malformed_relationships_are_ignored(self):
        release = {
            "relations": [
                None,
                "invalid",
                {"target-type": "url", "url": "bad"},
                {"target-type": "url", "url": {"resource": PRODUCT_URL}},
            ]
        }
        self.assertEqual(plugin.relationship_urls(release), [PRODUCT_URL])

    def test_mixed_media_not_treated_as_single_format(self):
        candidate = plugin.parse_product(product_html(), PRODUCT_URL)
        mixed = dict(candidate, format="mixed")
        self.assertIsNone(
            plugin.choose_candidate(
                dict(self.wanted(), format="mixed"), [mixed], "strict"
            )
        )
        self.assertIsNone(plugin.choose_candidate(self.wanted(), [mixed], "relaxed"))

    def test_product_without_valid_artist_is_skipped(self):
        malformed = dict(
            PRODUCT, subjectOf=dict(PRODUCT["subjectOf"], byArtist=[{"name": None}])
        )
        html = (
            '<script type="application/ld+json">' + json.dumps(malformed) + "</script>"
        )
        self.assertIsNone(plugin.parse_product(html, PRODUCT_URL))


class NetworkTests(unittest.TestCase):
    provider = Tests.provider
    setUp = Tests.setUp

    def test_silent_cancel_resumes_queue_once(self):
        provider = self.provider("0710347134121")
        url = plugin.cover_urls("0710347134121")[0]
        requests, active, pending = attach_network(provider, {url: None})
        provider.queue_images()
        drain_callbacks()
        self.assertEqual(requests, [url])
        pending[0].aborted = True
        timers[-1].callback()
        drain_callbacks()
        self.assertEqual(provider.finished, 1)
        self.assertFalse(active)
        pending[0].handler(b"x" * 1500, None, 0)
        drain_callbacks()
        self.assertEqual(provider.finished, 1)
        self.assertEqual(provider.queued, [])

    def test_removed_album_stops_pending_lookup(self):
        provider = self.provider("0710347134121")
        url = plugin.cover_urls("0710347134121")[0]
        requests, _, pending = attach_network(provider, {url: None})
        provider.queue_images()
        drain_callbacks()
        provider.album.tagger.albums.clear()
        plugin._album_removed(provider.api, provider.album)
        pending[0].handler(b"x" * 1500, None, 0)
        drain_callbacks()
        self.assertTrue(pending[0].aborted)
        self.assertNotIn(provider, plugin._ACTIVE)
        self.assertEqual(requests, [url])
        self.assertEqual(provider.finished, 0)
        self.assertEqual(provider.queued, [])

    def test_disable_cancels_active_request(self):
        provider = self.provider("0710347134121")
        url = plugin.cover_urls("0710347134121")[0]
        requests, active, pending = attach_network(provider, {url: None})
        provider.queue_images()
        drain_callbacks()
        plugin.disable()
        drain_callbacks()
        self.assertTrue(pending[0].aborted)
        self.assertFalse(active)
        self.assertEqual(provider.finished, 1)
        self.assertEqual(requests, [url])

    def test_rate_limit_stops_fallback_and_new_lookup(self):
        provider = self.provider("0710347134121")
        url = plugin.cover_urls("0710347134121")[0]
        requests, active, _ = attach_network(provider, {url: (429, b"")})
        provider.queue_images()
        drain_callbacks()
        self.assertEqual(requests, [url])
        self.assertFalse(active)
        self.assertEqual(provider.finished, 1)
        other = self.provider("0710347134121")
        self.assertEqual(other.queue_images(), CoverArtProvider.QueueState.FINISHED)

    def test_invalid_and_tiny_images_fall_back(self):
        provider = self.provider("0710347134121")
        urls = plugin.cover_urls("0710347134121")
        requests, active, _ = attach_network(
            provider,
            {
                urls[0]: b"invalid" * 200,
                urls[1]: b"tiny" * 300,
                urls[2]: b"x" * 1500,
            },
        )
        provider.queue_images()
        drain_callbacks()
        self.assertEqual(requests, urls)
        self.assertFalse(active)
        self.assertEqual([image.url for image in provider.queued], [urls[2]])

    def test_excessive_pixel_count_falls_back(self):
        provider = self.provider("0710347134121")
        urls = plugin.cover_urls("0710347134121")
        requests, active, _ = attach_network(
            provider, {urls[0]: b"huge" * 300, urls[1]: b"x" * 1500}
        )
        provider.queue_images()
        drain_callbacks()
        self.assertEqual(requests, urls[:2])
        self.assertFalse(active)
        self.assertEqual([image.url for image in provider.queued], [urls[1]])

    def test_deadline_aborts_silent_request(self):
        provider = self.provider("0710347134121")
        url = plugin.cover_urls("0710347134121")[0]
        requests, active, pending = attach_network(provider, {url: None})
        with patch.object(plugin, "monotonic", return_value=1000):
            provider.queue_images()
            drain_callbacks()
        with patch.object(
            plugin, "monotonic", return_value=1000 + plugin.REQUEST_DEADLINE
        ):
            timers[-1].callback()
            drain_callbacks()
        self.assertTrue(pending[0].aborted)
        self.assertFalse(active)
        self.assertEqual(requests, [url])
        self.assertEqual(provider.finished, 1)

    def test_request_budget_stops_additional_fallback(self):
        provider = self.provider("0710347134121")
        requests, active, _ = attach_network(provider)
        with patch.object(plugin, "MAX_REQUESTS", 1):
            provider.queue_images()
            drain_callbacks()
        self.assertEqual(requests, plugin.cover_urls("0710347134121")[:1])
        self.assertFalse(active)
        self.assertEqual(provider.finished, 1)


class FilterTests(unittest.TestCase):
    def config_api(self, square_only=False):
        config = PluginConfig()
        config.register_option("square_only", False)
        config["square_only"] = square_only
        return types.SimpleNamespace(
            plugin_config=config, logger=types.SimpleNamespace(debug=lambda *a: None)
        )

    def test_preloaded_image_missing_format_is_repaired(self):
        image = plugin.JPCCoverArtImage(data=b"x" * 1500)
        info = types.SimpleNamespace(
            width=2400,
            height=2400,
            format_info=None,
            mime="image/jpeg",
            extension=".jpg",
        )
        self.assertTrue(
            plugin.filter_jpc_image(self.config_api(), image.data, info, None, image)
        )
        self.assertIs(info.format_info, JPEG_FORMAT)
        self.assertEqual(info.mime, "image/jpeg")
        self.assertEqual(info.extension, ".jpg")

    def test_native_download_filter_rejects_rectangle_only_when_enabled(self):
        image = plugin.JPCCoverArtImage(
            url="https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg"
        )
        info = types.SimpleNamespace(width=2400, height=2170, format_info=JPEG_FORMAT)
        self.assertFalse(
            plugin.filter_jpc_image(self.config_api(True), b"", info, None, image)
        )
        self.assertTrue(
            plugin.filter_jpc_image(self.config_api(False), b"", info, None, image)
        )
        self.assertIs(info.format_info, JPEG_FORMAT)
        info.height = 2400
        self.assertTrue(
            plugin.filter_jpc_image(self.config_api(True), b"", info, None, image)
        )

    def test_filter_does_not_affect_other_providers(self):
        info = types.SimpleNamespace(width=2400, height=2170, format_info=None)
        self.assertTrue(
            plugin.filter_jpc_image(
                self.config_api(True), b"invalid", info, None, CoverArtImage()
            )
        )
        self.assertIsNone(info.format_info)

    def test_missing_format_with_invalid_data_is_rejected(self):
        info = types.SimpleNamespace(width=600, height=600, format_info=None)
        self.assertFalse(
            plugin.filter_jpc_image(
                self.config_api(), b"invalid", info, None, plugin.JPCCoverArtImage()
            )
        )


if __name__ == "__main__":
    unittest.main()
