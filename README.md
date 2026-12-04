# JPC Cover Art for MusicBrainz Picard 3

Early test version (0.2.1). A standalone cover art provider using a barcode, a MusicBrainz JPC relationship, or an artist/album search, with no external Python dependencies or API keys.

## Installation

In Picard 3, open Options > Plugins and use Install Plugin to install
from the repository URL:

```text
https://github.com/chrober/picard-plugin-jpc-coverart
```

Enable the plugin, then enable **JPC** in Options > Cover Art > Cover Art
Providers. Place it after the Cover Art Archive release provider and before
the release-group fallback if you prefer edition-specific artwork.
Reload a release with a barcode or artist/album metadata and no cover returned by earlier providers.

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

**Only accept square cover images** (off by default) requires equal original
width and height for JPC images. Rectangular covers are skipped, never cropped,
padded or stretched by the plugin. The next size or enabled lookup method is
tried where applicable; other providers are unaffected.

### Lookup methods
Enable or disable barcode, JPC product URL relationship, and artist/album search independently.
Methods run in that order. The first valid downloaded image is queued for Picard processing.
Search reads at most six product pages, checks structured product metadata, and caches up
to 48 successful HTML responses in memory. Strict mode (default) requires matching artist,
title, format and catalogue number or matching track order plus year/label evidence;
known contradictory edition fields and tied distinct barcodes are rejected. Relaxed mode
requires matching artist/title and rejects known barcode or format conflicts, then ranks
edition evidence. Release group mode allows different editions and selects the first
matching artist/title. No automatic MusicBrainz edits are made.

## Scope and limitations

- Direct barcode lookup supports EAN-13 and UPC-A with check digit validation.
- Front cover only; uses the observed JPC image URL pattern with configurable requested width (2400 by default). Actual image dimensions depend on the source available from JPC and Picard's cover art settings.
- Barcode-only lookups use Picard's native queue. Alternative methods use asynchronous downloads and queue the first valid image; if Picard subsequently filters it out, the next provider is used.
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
  the alternative lookup workflow and actual search URL/HTML need manual integration testing. A successful response with smaller actual dimensions is accepted; the server's placeholder behavior has not been verified.

## Picard compatibility

Picard 3.0.5 reconstructs metadata for preloaded images without `format_info`.
A JPC-only cover art filter restores the detected format before Picard's normal
processing, avoiding the encoding error without downloading the image twice.
The workaround is inactive when Picard already supplies format information.

## Tests

```sh
python -m unittest discover -s tests -v
```

API documentation: https://github.com/metabrainz/picard/tree/master/docs/PLUGINSV3

License: GPL-2.0-or-later.
