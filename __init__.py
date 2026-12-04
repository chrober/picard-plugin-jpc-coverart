"""JPC Cover Art provider for the Picard 3 plugin API."""

from picard.plugin3.api import CoverArtImage, CoverArtProvider

from .barcode import DEFAULT_IMAGE_WIDTH, WIDTH_OPTION, cover_urls, normalize_barcode
from .options import JPCOptions


class JPCCoverArtImage(CoverArtImage):
    sourceprefix = "JPC"
    # JPC only supplies a front image. Picard skips untyped-source candidates
    # once a front image has been accepted, even when other artwork is wanted.
    # Explicit front metadata is still attached to each candidate.
    support_types = False


class JPCProvider(CoverArtProvider):
    NAME = "jpc"
    TITLE = "JPC"
    OPTIONS = JPCOptions

    def enabled(self):
        return super().enabled() and bool(normalize_barcode(self.metadata.get("barcode")))

    def queue_images(self):
        width = self.api.plugin_config.get(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
        if not self.coverart.front_image_found:
            for url in cover_urls(self.metadata.get("barcode"), width):
                self.queue_put(JPCCoverArtImage(url=url, types=["front"], is_front=True))
        return self.QueueState.FINISHED


def enable(api):
    api.plugin_config.register_option(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
    api.register_cover_art_provider(JPCProvider)
