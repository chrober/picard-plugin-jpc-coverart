"""JPC Cover Art provider for the Picard 3 plugin API."""
from collections import OrderedDict
from itertools import count

from PyQt6.QtCore import QTimer
from picard.plugin3.api import CoverArtImage, CoverArtProvider
from picard.util.imageinfo import IdentificationError, identify

from .barcode import DEFAULT_IMAGE_WIDTH, WIDTH_OPTION, cover_urls, normalize_barcode
from .lookup import (DEFAULTS, MODES, choose_candidate, parse_product, relationship_urls,
                     release_facts, search_results, search_url)
from .options import JPCOptions

_CACHE = OrderedDict()
_TASKS = count()


class JPCCoverArtImage(CoverArtImage):
    sourceprefix = "JPC"
    support_types = False


def _square(width, height):
    return width > 0 and width == height


def filter_jpc_image(api, data, image_info, album, image):
    """Repair Picard 3.0.5 preloaded-image metadata and filter only JPC art."""
    if not isinstance(image, JPCCoverArtImage):
        return True
    if api.plugin_config["square_only"] and not _square(image_info.width, image_info.height):
        api.logger.debug("JPC rejected non-square cover: %s x %s",
                         image_info.width, image_info.height)
        return False

    # Picard 3.0.5 reconstructs ImageInfo for preloaded CoverArtImage data
    # without format_info. The same object is passed to the image processors
    # after filters, so restore the detected format here before processing.
    # No-op on versions which already preserve format_info.
    if image_info.format_info is None:
        try:
            detected = identify(data)
        except IdentificationError:
            api.logger.debug("JPC rejected unrecognized image data")
            return False
        image_info.format_info = detected.format_info
        if image_info.format_info is None:
            return False
        image_info.mime = detected.format_info.mime
        image_info.extension = detected.format_info.extension
    return True


class JPCProvider(CoverArtProvider):
    NAME = "jpc"
    TITLE = "JPC"
    OPTIONS = JPCOptions

    def _setting(self, key):
        value = self.api.plugin_config[key]
        return DEFAULTS[key] if value is None else value

    def _release(self):
        return getattr(self, "release", None) or {}

    def _methods(self):
        return (self._setting("barcode_lookup") and normalize_barcode(self.metadata.get("barcode")),
                relationship_urls(self._release()) if self._setting("url_lookup") else [],
                bool(self._setting("search_lookup") and self.metadata.get("albumartist") and self.metadata.get("album")))

    def enabled(self):
        return super().enabled() and any(self._methods())

    def queue_images(self):
        if self.coverart.front_image_found:
            return self.QueueState.FINISHED
        barcode, relations, search = self._methods()
        self.width = self.api.plugin_config[WIDTH_OPTION]
        self.square_only = self._setting("square_only")
        if not relations and not search:
            for url in cover_urls(barcode, self.width):
                self.queue_put(JPCCoverArtImage(url=url, types=["front"], is_front=True))
            return self.QueueState.FINISHED
        self._seen = set()
        self._relations = iter(relations)
        self._search = search
        self._done = False
        self._wanted = release_facts(self.metadata, self._release())
        self._mode = self._setting("matching")
        if self._mode not in MODES:
            self._mode = "strict"
        QTimer.singleShot(0, lambda: self._try_images(cover_urls(barcode, self.width), self._next_relation))
        return self.QueueState.WAIT

    def _finish(self):
        if not self._done:
            self._done = True
            QTimer.singleShot(0, self.next_in_queue)

    def _request(self, url, callback, cache=False):
        if cache and url in _CACHE:
            _CACHE.move_to_end(url)
            callback(_CACHE[url])
            return
        task = f"jpc_lookup_{next(_TASKS)}"

        def received(data, http, error):
            try:
                payload = bytes(data) if not error and data else None
                if cache and payload:
                    _CACHE[url] = payload.decode("utf-8", errors="replace")
                    while len(_CACHE) > 48:
                        _CACHE.popitem(last=False)
                    payload = _CACHE[url]
                callback(payload)
            except Exception as exc:
                self.api.logger.error("JPC lookup failed: %s", exc)
                self._finish()
            finally:
                self.api.complete_album_task(self.album, task)

        try:
            self.api.add_album_task(self.album, task, "JPC cover art lookup",
                request_factory=lambda: self.api.web_service.download_url(
                    url=url, handler=received, priority=True))
        except Exception as exc:
            self.api.logger.error("JPC request could not be started: %s", exc)
            self._finish()

    def _try_images(self, urls, otherwise):
        pending = iter(urls)
        def advance():
            if self._done:
                return
            url = next((u for u in pending if u not in self._seen), None)
            if not url:
                otherwise()
                return
            self._seen.add(url)

            def received(data):
                if data and len(data) >= 1000:
                    try:
                        image = JPCCoverArtImage(url=url, data=data, types=["front"], is_front=True)
                    except Exception:
                        self.api.logger.debug("JPC rejected image %s", url)
                    else:
                        if self.square_only and not _square(image.width, image.height):
                            self.api.logger.debug("JPC rejected non-square cover: %s x %s",
                                                  image.width, image.height)
                        else:
                            self.queue_put(image)
                            self._finish()
                            return
                advance()
            self._request(url, received)
        advance()

    def _next_relation(self):
        url = next(self._relations, None)
        if not url:
            self._start_search()
            return
        self.api.logger.debug("JPC relationship lookup: %s", url)

        def received(html):
            product = parse_product(html, url) if html else None
            if product and (not self._wanted["barcode"] or product["barcode"] == self._wanted["barcode"]):
                self._try_images(cover_urls(product["barcode"], self.width), self._next_relation)
            else:
                self._next_relation()
        self._request(url, received, cache=True)

    def _start_search(self):
        if not self._search:
            self._finish()
            return
        url = search_url(self._wanted["artist"], self._wanted["title"])
        self.api.logger.debug("JPC artist and album search: %s", url)

        def received(html):
            self._products = iter(search_results(html) if html else [])
            self._candidates = []
            self._next_product()
        self._request(url, received, cache=True)

    def _next_product(self):
        url = next(self._products, None)
        if not url:
            candidate = choose_candidate(self._wanted, self._candidates, self._mode)
            self.api.logger.debug("JPC %s matching result: %s", self._mode, candidate["url"] if candidate else "none")
            if candidate:
                self._try_images(cover_urls(candidate["barcode"], self.width), self._finish)
            else:
                self._finish()
            return

        def received(html):
            candidate = parse_product(html, url) if html else None
            if candidate:
                self._candidates.append(candidate)
            self._next_product()
        self._request(url, received, cache=True)


def enable(api):
    _CACHE.clear()
    api.plugin_config.register_option(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
    for key, default in DEFAULTS.items():
        api.plugin_config.register_option(key, default)
    api.register_cover_art_provider(JPCProvider)
    api.register_cover_art_filter(filter_jpc_image)
