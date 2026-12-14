"""Native Cover Art > JPC settings page."""

from PyQt6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLabel, QVBoxLayout
from picard.plugin3.api import ProviderOptions

from .barcode import IMAGE_WIDTHS, WIDTH_OPTION, normalize_width
from .lookup import DEFAULTS, MODES


class JPCOptions(ProviderOptions):
    NAME = "provider_jpc"
    TITLE = "JPC"
    OPTIONS = {
        WIDTH_OPTION: {"widgets": ["image_width"]},
        **{key: {"widgets": [key]} for key in DEFAULTS},
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image_width = QComboBox(self)
        for width in IMAGE_WIDTHS:
            self.image_width.addItem(f"{width} px", width)

        form = QFormLayout()
        form.addRow(
            self.api.tr("options.width", "Requested image width:"), self.image_width
        )
        hint = QLabel(
            self.api.tr(
                "options.width_hint",
                "If a download fails, the next smaller size is tried. Actual image dimensions depend on the artwork available from JPC. Picard's cover art processing settings still apply.",
            ),
            self,
        )
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(hint)
        self.square_only = QCheckBox(
            self.api.tr("options.square", "Only accept square cover images"), self
        )
        self.square_only.setToolTip(
            self.api.tr(
                "options.square_hint",
                "Require equal image width and height. Non-square JPC images are skipped, not cropped or stretched.",
            )
        )
        layout.addWidget(self.square_only)
        layout.addWidget(
            QLabel(self.api.tr("options.methods", "Lookup methods (in order):"), self)
        )
        for key, label in (
            ("barcode_lookup", self.api.tr("options.barcode", "Barcode lookup")),
            ("url_lookup", self.api.tr("options.url", "JPC URL relationship lookup")),
            ("search_lookup", self.api.tr("options.search", "Artist and album search")),
        ):
            checkbox = QCheckBox(label, self)
            setattr(self, key, checkbox)
            layout.addWidget(checkbox)
        self.matching = QComboBox(self)
        for mode, label in zip(
            MODES,
            (
                self.api.tr("options.strict", "Strict release matching"),
                self.api.tr("options.relaxed", "Relaxed release matching"),
                self.api.tr("options.group", "Release group matching"),
            ),
        ):
            self.matching.addItem(label, mode)
        match_form = QFormLayout()
        match_form.addRow(
            self.api.tr("options.matching", "Search matching:"), self.matching
        )
        layout.addLayout(match_form)
        self.search_lookup.toggled.connect(self.matching.setEnabled)
        match_hint = QLabel(
            self.api.tr(
                "options.match_hint",
                "Strict requires edition evidence; relaxed allows some metadata differences; release group may use another edition.",
            ),
            self,
        )
        match_hint.setWordWrap(True)
        layout.addWidget(match_hint)
        self.ignore_artist_genre_suffix = QCheckBox(
            self.api.tr("options.genre_suffix", "Ignore JPC artist genre suffixes"),
            self,
        )
        self.ignore_artist_genre_suffix.setToolTip(
            self.api.tr(
                "options.genre_suffix_hint",
                "Allow known trailing genre suffixes, e.g. Hour Glass (R&B), when matching artist names. This may match different artists with the same name. Edition checks still apply.",
            )
        )
        layout.addWidget(self.ignore_artist_genre_suffix)
        self.search_lookup.toggled.connect(self.ignore_artist_genre_suffix.setEnabled)
        layout.addStretch()

    def load(self):
        width = normalize_width(self.api.plugin_config[WIDTH_OPTION])
        self.image_width.setCurrentIndex(self.image_width.findData(width))
        for key in (
            "barcode_lookup",
            "url_lookup",
            "search_lookup",
            "square_only",
            "ignore_artist_genre_suffix",
        ):
            value = self.api.plugin_config[key]
            getattr(self, key).setChecked(
                DEFAULTS[key] if value is None else bool(value)
            )
        mode = self.api.plugin_config["matching"]
        self.matching.setCurrentIndex(
            self.matching.findData(mode if mode in MODES else "strict")
        )
        self.matching.setEnabled(self.search_lookup.isChecked())
        self.ignore_artist_genre_suffix.setEnabled(self.search_lookup.isChecked())

    def save(self):
        self.api.plugin_config[WIDTH_OPTION] = normalize_width(
            self.image_width.currentData()
        )
        for key in (
            "barcode_lookup",
            "url_lookup",
            "search_lookup",
            "square_only",
            "ignore_artist_genre_suffix",
        ):
            self.api.plugin_config[key] = getattr(self, key).isChecked()
        self.api.plugin_config["matching"] = self.matching.currentData() or "strict"
