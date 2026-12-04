"""Native Cover Art > JPC settings page."""

from PyQt6.QtWidgets import QComboBox, QFormLayout, QLabel, QVBoxLayout
from picard.plugin3.api import ProviderOptions

from .barcode import DEFAULT_IMAGE_WIDTH, IMAGE_WIDTHS, WIDTH_OPTION, normalize_width


class JPCOptions(ProviderOptions):
    NAME = "provider_jpc"
    TITLE = "JPC"
    OPTIONS = {WIDTH_OPTION: {"widgets": ["image_width"]}}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image_width = QComboBox(self)
        for width in IMAGE_WIDTHS:
            self.image_width.addItem(f"{width} px", width)

        form = QFormLayout()
        form.addRow("Requested image width:", self.image_width)
        hint = QLabel(
            "If a download fails, the next smaller size is tried. Actual image dimensions depend on the artwork available from JPC. "
            "Picard's cover art processing settings still apply.",
            self,
        )
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addStretch()

    def load(self):
        width = normalize_width(self.api.plugin_config.get(WIDTH_OPTION, DEFAULT_IMAGE_WIDTH))
        self.image_width.setCurrentIndex(self.image_width.findData(width))

    def save(self):
        self.api.plugin_config[WIDTH_OPTION] = normalize_width(self.image_width.currentData())
