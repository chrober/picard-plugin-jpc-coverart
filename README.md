# JPC Cover Art for MusicBrainz Picard 3

Early test version (0.1.4). A standalone cover art provider using an exact
release barcode, with no external Python dependencies or API keys.

## Installation

In Picard 3, open Options > Plugins and use Install Plugin to install
from the repository URL:

```text
https://github.com/chrober/picard-plugin-jpc-coverart
```

Enable the plugin, then enable **JPC** in Options > Cover Art > Cover Art
Providers. Place it after the Cover Art Archive release provider and before
the release-group fallback if you prefer edition-specific artwork.
Reload a release with a valid barcode and no cover returned by earlier providers.

Example: Strange Kind Of Women – Made In Germany I: Live, EAN 0710347134121.
The observed JPC URL is:
https://media1.jpc.de/image/w2400/front/0/0710347134121.jpg

## Configuration

Open **Options > Cover Art > JPC** and select the requested image width:
600, 1200 or 2400 px (default). The setting is stored in Picard's plugin
configuration. Save the settings and reload the release to request the
selected size. This is the maximum requested width: if a download fails, Picard
tries the next smaller candidate (2400 → 1200 → 600, or 1200 → 600).
Once a front image is accepted, the remaining candidates are skipped.
Picard's separate cover art processing settings still apply.

## Scope and limitations

- EAN-13 and UPC-A only, with GTIN check digit validation.
- Front cover only; uses the observed JPC image URL pattern with configurable requested width (2400 by default). Actual image dimensions depend on the source available from JPC and Picard's cover art settings.
- Uses Picard's standard cover art queue for descending-width fallback. It does
  not query by artist or title, and skips releases without supported barcodes.
- No MusicBrainz edits, no Cover Art Archive uploads. Picard handles storage
  and embedding using the user's own cover art settings.
- No official JPC API or license for public redistribution is assumed.
  JPC image availability and use remain subject to the applicable rights and
  terms. Do not use this prototype for bulk downloads or redistribution.
- Direct barcode URL lookup is not an official documented JPC API. Missing
  images and placeholder responses still need live verification. A valid barcode alone does not establish that JPC has
  the exact cover. Inspect the returned image before saving.
- The provider API was checked against Picard 3.0.5 source; offline tests use
  a mock API matching Picard's configuration access (including the absence of dict.get()). The original 600-pixel provider has been manually verified in Picard;
  the configurable width, native options page and fallback still need a manual integration test. A successful response with smaller actual dimensions is accepted; the server's placeholder behavior has not been verified.

## Tests

```sh
python -m unittest discover -s tests -v
```

API documentation: https://github.com/metabrainz/picard/tree/master/docs/PLUGINSV3

License: GPL-2.0-or-later.
