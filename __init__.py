"""JPC Cover Art provider for the Picard 3 plugin API."""

from picard.plugin3.api import CoverArtImage, CoverArtProvider

from .barcode import DEFAULT_IMAGE_WIDTH, WIDTH_OPTION, cover_url, normalize_barcode
from .options import JPCOptions


class JPCCoverArtImage(CoverArtImage):
    sourceprefix = "JPC"
    support_types = True


class JPCProvider(CoverArtProvider):
    NAME = "jpc"
    TITLE = "JPC"
    OPTIONS = JPCOptions

    def enabled(self):
        return super().enabled() and bool(normalize_barcode(self.metadata.get("barcode")))

    def queue_images(self):
        width = self.api.plugin_config.get(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
        url = cover_url(self.metadata.get("barcode"), width)
        if url and not self.coverart.front_image_found:
            self.queue_put(JPCCoverArtImage(url=url, types=["front"], is_front=True))
        return self.QueueState.FINISHED


def enable(api):
    api.plugin_config.register_option(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH)
    api.register_cover_art_provider(JPCProvider)
