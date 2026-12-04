"""JPC Cover Art provider for the Picard 3 plugin API."""

from picard.plugin3.api import CoverArtImage, CoverArtProvider

from .barcode import cover_url


class JPCCoverArtImage(CoverArtImage):
    sourceprefix = "JPC"
    support_types = True


class JPCProvider(CoverArtProvider):
    NAME = "jpc"
    TITLE = "JPC"

    def enabled(self):
        return super().enabled() and bool(cover_url(self.metadata.get("barcode")))

    def queue_images(self):
        url = cover_url(self.metadata.get("barcode"))
        if url and not self.coverart.front_image_found:
            self.queue_put(JPCCoverArtImage(url=url, types=["front"], is_front=True))
        return self.QueueState.FINISHED


def enable(api):
    api.register_cover_art_provider(JPCProvider)
