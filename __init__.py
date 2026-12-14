"""JPC Cover Art provider for the Picard 3 plugin API."""

from collections import OrderedDict
from itertools import count
from time import monotonic

from PyQt6.QtCore import QTimer
from PyQt6.QtNetwork import QNetworkReply
from picard.plugin3.api import CoverArtImage, CoverArtProvider
from picard.util.imageinfo import IdentificationError, identify

from .barcode import DEFAULT_IMAGE_WIDTH, WIDTH_OPTION, cover_urls, normalize_barcode
from .lookup import (
    DEFAULTS,
    MODES,
    choose_candidate,
    parse_product,
    relationship_urls,
    release_facts,
    search_results,
    search_url,
)
from .options import JPCOptions

_CACHE = OrderedDict()
_TASKS = count()
_ACTIVE = set()
_COOLDOWN_UNTIL = 0.0
MAX_REQUESTS = 24
REQUEST_DEADLINE = 120
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000


class JPCCoverArtImage(CoverArtImage):
    sourceprefix = "JPC"
    support_types = False


def _square(width, height):
    return width > 0 and width == height


def filter_jpc_image(api, data, image_info, album, image):
    """Repair Picard 3.0.5 preloaded-image metadata and filter only JPC art."""
    if not isinstance(image, JPCCoverArtImage):
        return True
    if api.plugin_config["square_only"] and not _square(
        image_info.width, image_info.height
    ):
        api.logger.debug(
            "JPC rejected non-square cover: %s x %s",
            image_info.width,
            image_info.height,
        )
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
        return (
            self._setting("barcode_lookup")
            and normalize_barcode(self.metadata.get("barcode")),
            relationship_urls(self._release()) if self._setting("url_lookup") else [],
            bool(
                self._setting("search_lookup")
                and self.metadata.get("albumartist")
                and self.metadata.get("album")
            ),
        )

    def enabled(self):
        return super().enabled() and any(self._methods())

    def _album_present(self):
        return self.album.tagger.albums.get(self.album.id) is self.album

    def queue_images(self):
        if (
            not self._album_present()
            or self.coverart.front_image_found
            or monotonic() < _COOLDOWN_UNTIL
        ):
            return self.QueueState.FINISHED
        barcode, relations, search = self._methods()
        if not (barcode or relations or search):
            return self.QueueState.FINISHED
        self.width = self.api.plugin_config[WIDTH_OPTION]
        self.square_only = self._setting("square_only")
        self._seen = set()
        self._relations = iter(relations)
        self._search = search
        self._done = False
        self._cancel_request = None
        self._request_count = 0
        self._wanted = release_facts(self.metadata, self._release())
        self._ignore_artist_genre_suffix = self._setting("ignore_artist_genre_suffix")
        self._mode = self._setting("matching")
        if self._mode not in MODES:
            self._mode = "strict"
        _ACTIVE.add(self)
        QTimer.singleShot(0, lambda: self._start_lookup(barcode))
        return self.QueueState.WAIT

    def _start_lookup(self, barcode):
        try:
            self._try_images(cover_urls(barcode, self.width), self._next_relation)
        except Exception as exc:
            self.api.logger.error("JPC lookup initialization failed: %s", exc)
            self._finish()

    def _finish(self):
        if self._done:
            return
        self._done = True
        _ACTIVE.discard(self)
        if self._album_present():
            QTimer.singleShot(0, self._resume)

    def _resume(self):
        if self._album_present():
            self.next_in_queue()

    def cancel(self):
        if self._cancel_request:
            self._cancel_request()
        else:
            self._finish()

    def _can_continue(self):
        if self._done:
            return False
        if (
            not self._album_present()
            or self.coverart.front_image_found
            or monotonic() < _COOLDOWN_UNTIL
        ):
            self._finish()
            return False
        return True

    def _request(self, url, callback, cache=False):
        if not self._can_continue():
            return
        if cache and url in _CACHE:
            self.api.logger.debug("JPC HTML cache hit: %s", url)
            _CACHE.move_to_end(url)
            try:
                callback(_CACHE[url])
            except Exception as exc:
                self.api.logger.error("JPC cached response failed: %s", exc)
                self._finish()
            return
        if self._request_count >= MAX_REQUESTS:
            self.api.logger.debug("JPC request budget exhausted")
            self._finish()
            return
        self._request_count += 1
        task = f"jpc_lookup_{next(_TASKS)}"
        pending = None
        settled = False
        deadline = monotonic() + REQUEST_DEADLINE
        timer = QTimer()
        timer.setInterval(1000)

        def settle(data=None, http=None, error=None, *, cancel=False, abort=False):
            global _COOLDOWN_UNTIL
            nonlocal settled
            if settled:
                return
            settled = True
            timer.stop()
            timer.deleteLater()
            self._cancel_request = None
            try:
                if abort and pending is not None and not pending.aborted:
                    try:
                        self.api.web_service.abort_task(pending)
                    except (RuntimeError, ValueError, AttributeError) as exc:
                        self.api.logger.debug("JPC request already disposed: %s", exc)
                if cancel or error == QNetworkReply.NetworkError.OperationCanceledError:
                    self._finish()
                    return
                if not self._can_continue():
                    return
                status = (
                    self.api.web_service.http_response_code(http)
                    if http is not None
                    else 0
                )
                if status in (401, 403, 429, 503):
                    if status in (429, 503):
                        _COOLDOWN_UNTIL = max(_COOLDOWN_UNTIL, monotonic() + 60)
                    self.api.logger.debug("JPC lookup stopped after HTTP %s", status)
                    self._finish()
                    return
                limit = MAX_HTML_BYTES if cache else MAX_IMAGE_BYTES
                payload = (
                    bytes(data) if not error and data and len(data) <= limit else None
                )
                if cache and payload:
                    payload = payload.decode("utf-8", errors="replace")
                    _CACHE[url] = payload
                    while len(_CACHE) > 48:
                        _CACHE.popitem(last=False)
                callback(payload)
            except Exception as exc:
                self.api.logger.error("JPC lookup failed: %s", exc)
                self._finish()
            finally:
                # Picard already clears tasks when an album is removed.
                if self._album_present():
                    try:
                        self.api.complete_album_task(self.album, task)
                    except Exception as exc:
                        self.api.logger.error("JPC task cleanup failed: %s", exc)
                        self._finish()

        def watchdog():
            # Picard can silently discard canceled requests without calling a handler.
            if not self._album_present() or (pending is not None and pending.aborted):
                settle(cancel=True, abort=True)
            elif monotonic() >= deadline:
                self.api.logger.debug("JPC request deadline exceeded")
                settle(cancel=True, abort=True)

        def start_request():
            nonlocal pending
            pending = self.api.web_service.download_url(
                url=url, handler=settle, priority=True
            )
            return pending

        self._cancel_request = lambda: settle(cancel=True, abort=True)
        timer.timeout.connect(watchdog)
        try:
            self.api.add_album_task(
                self.album, task, "JPC cover art lookup", request_factory=start_request
            )
            if not settled:
                timer.start()
        except Exception as exc:
            self.api.logger.error("JPC request could not be started: %s", exc)
            settle(cancel=True, abort=True)

    def _try_images(self, urls, otherwise):
        urls = tuple(urls)
        pending = iter(urls)

        def advance():
            if not self._can_continue():
                return
            url = next((u for u in pending if u not in self._seen), None)
            if not url:
                otherwise()
                return
            self._seen.add(url)

            def received(data):
                if data and len(data) >= 1000:
                    try:
                        info = identify(data)
                        if not (
                            100 <= info.width
                            and 100 <= info.height
                            and info.width * info.height <= MAX_IMAGE_PIXELS
                        ):
                            self.api.logger.debug(
                                "JPC rejected image dimensions: %s x %s",
                                info.width,
                                info.height,
                            )
                            advance()
                            return
                        image = JPCCoverArtImage(
                            url=url, data=data, types=["front"], is_front=True
                        )
                    except Exception:
                        self.api.logger.debug("JPC rejected image %s", url)
                    else:
                        if self.square_only and not _square(image.width, image.height):
                            self.api.logger.debug(
                                "JPC rejected non-square cover: %s x %s",
                                image.width,
                                image.height,
                            )
                            # Width variants share the same source artwork. Do not
                            # download the remaining sizes or retry via another method.
                            self._seen.update(urls)
                            otherwise()
                            return
                        self.queue_put(image)
                        self._finish()
                        return
                advance()

            self._request(url, received)

        advance()

    def _next_relation(self):
        if not self._can_continue():
            return
        url = next(self._relations, None)
        if not url:
            self._start_search()
            return
        self.api.logger.debug("JPC relationship lookup: %s", url)

        def received(html):
            product = parse_product(html, url) if html else None
            if product and (
                not self._wanted["barcode"]
                or product["barcode"] == self._wanted["barcode"]
            ):
                self._try_images(
                    cover_urls(product["barcode"], self.width), self._next_relation
                )
            else:
                self.api.logger.debug(
                    "JPC relationship rejected: %s (%s)",
                    url,
                    "barcode conflict" if product else "no usable product metadata",
                )
                self._next_relation()

        self._request(url, received, cache=True)

    def _start_search(self):
        if not self._search:
            self._finish()
            return
        url = search_url(self._wanted["artist"], self._wanted["title"])
        self.api.logger.debug("JPC artist and album search: %s", url)

        def received(html):
            products = (
                search_results(html, self._wanted["artist"], self._wanted["title"])
                if html
                else []
            )
            self.api.logger.debug("JPC search selected %s product links", len(products))
            self._products = iter(products)
            self._candidates = []
            self._next_product()

        self._request(url, received, cache=True)

    def _next_product(self):
        url = next(self._products, None)
        if not url:
            candidate = choose_candidate(
                self._wanted,
                self._candidates,
                self._mode,
                debug=self.api.logger.debug,
                ignore_artist_genre_suffix=self._ignore_artist_genre_suffix,
            )
            self.api.logger.debug(
                "JPC %s matching result: %s",
                self._mode,
                candidate["url"] if candidate else "none",
            )
            if candidate:
                self._try_images(
                    cover_urls(candidate["barcode"], self.width), self._finish
                )
            else:
                self._finish()
            return

        def received(html):
            candidate = parse_product(html, url) if html else None
            if candidate:
                self._candidates.append(candidate)
            else:
                self.api.logger.debug("JPC product has no usable metadata: %s", url)
            self._next_product()

        self._request(url, received, cache=True)


def enable(api):
    _CACHE.clear()
    api.plugin_config.register_option(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
    for key, default in DEFAULTS.items():
        api.plugin_config.register_option(key, default)
    api.register_cover_art_provider(JPCProvider)
    api.register_cover_art_filter(filter_jpc_image)
    api.register_album_post_removal_processor(_album_removed)


def _album_removed(api, album):
    for provider in tuple(_ACTIVE):
        if provider.album is album:
            provider.cancel()


def disable():
    for provider in tuple(_ACTIVE):
        provider.cancel()
    _CACHE.clear()
