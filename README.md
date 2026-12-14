# JPC Cover Art for MusicBrainz Picard 3

Development version (preparing 0.3.0). A standalone cover art provider using a barcode, a MusicBrainz JPC relationship, or an artist/album search, with no external Python dependencies or API keys.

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
padded or stretched by the plugin. Once a valid rectangular image is found,
the remaining sizes of that barcode are skipped, including in later lookup
methods. This assumes JPC scales a common source image, as observed in manual
tests. Failed downloads and invalid images still trigger the size fallback.
Other providers are unaffected.

### Lookup methods
Enable or disable barcode, JPC product URL relationship, and artist/album search independently.
Methods run in that order. The first valid downloaded image is queued for Picard processing.
Search reads at most six product pages. Book-category links are excluded before
applying that limit. Links whose slugs contain the artist and album words rank
first; within equally relevant links, known music categories rank ahead of
unknown categories and movies. Music DVDs and unknown categories remain eligible.
The actual match still requires structured product metadata; direct MusicBrainz
URL relationships are not subject to this search-only category filter. The plugin caches up
to 48 successful HTML responses in memory. Debug logs explain matching decisions,
cache hits and ambiguous results. Strict mode (default) requires matching artist,
title, format and catalogue number or matching track order plus year/label evidence;
known contradictory edition fields and tied distinct barcodes are rejected. Relaxed mode
requires matching artist/title and rejects known barcode or format conflicts, then ranks
edition evidence. Release group mode allows different editions and selects the first
matching artist/title. This is a title/artist heuristic, not a verification of a
MusicBrainz release-group identifier. No automatic MusicBrainz edits are made.

**Ignore JPC artist genre suffixes** (off by default) optionally accepts one
recognized trailing genre suffix on the JPC artist name, such as `Hour Glass (R&B)`.
Supported suffixes: R&B, Jazz, Rock, Pop, Blues, Soul, Funk and Metal. Other
parenthetical names and the MusicBrainz name remain unchanged. This option
applies to artist/album search in all three modes; title and edition rules
remain unchanged. It can conflate different artists with the same name, so
verify the artwork. Debug logs include both artist names on mismatch and
report when this exception is used.

## Scope and limitations

- Direct barcode lookup supports EAN-13 and UPC-A with check digit validation.
- Front cover only; uses the observed JPC image URL pattern with configurable requested width (2400 by default). Actual image dimensions depend on the source available from JPC and Picard's cover art settings.
- All lookup methods use Picard's asynchronous web service and queue the first valid image. If Picard subsequently filters it out, the next provider is used.
- No MusicBrainz edits, no Cover Art Archive uploads. Picard handles storage
  and embedding using the user's own cover art settings.
- No official JPC API or license for public redistribution is assumed.
  JPC image availability and use remain subject to the applicable rights and
  terms. Do not use this plugin for bulk downloads or redistribution.
- Direct barcode URL lookup is not an official documented JPC API. Missing
  images and placeholder responses still need live verification. A valid barcode alone does not establish that JPC has
  the exact cover. Inspect the returned image before saving.
- The provider API was checked against Picard 3.0.5 source; offline tests use
  a mock API matching Picard's configuration access (including the absence of dict.get()). The original 600-pixel provider has been manually verified in Picard;
  all three lookup methods have since been verified with real JPC responses in Picard.
  See [the manual test report](docs/TEST_REPORT.md) for verified scenarios and outstanding tests, and [the changelog](CHANGELOG.md) for release notes.
  A successful response with smaller actual dimensions is accepted; the server's placeholder behavior has not been verified.

## Intended use

JPC Cover Art is an independent, non-commercial open-source project intended
to help users manage cover artwork in their personal music collections.

The plugin retrieves publicly accessible images and product metadata directly
from JPC on behalf of the user. It does not redistribute artwork, maintain a
separate product database, or upload content to MusicBrainz or the Cover Art Archive.

This project is not affiliated with, endorsed by, or sponsored by JPC or
MusicBrainz. No rights to third-party artwork or metadata are granted by the
plugin's software license.

Users must comply with applicable copyright laws and third-party terms of use.
The plugin is not intended for commercial data extraction, systematic harvesting,
or redistribution of artwork. This describes the intended use of third-party
content, not additional restrictions on the GPL-licensed software.

No express permission from JPC has been obtained. Public accessibility and the
absence of a matching robots.txt exclusion do not establish a license or legal
authorization. See [third-party usage notes](docs/THIRD_PARTY_USAGE.md).

## Privacy and third-party service

When enabled, the provider sends HTTP requests directly to JPC using Picard's web service:

- Barcode lookup: the release EAN/UPC is included in the image URL.
- JPC relationship lookup: the linked product URL, including its product identifier.
- Artist and album search: the album artist and title are included in the search URL; up to six search-result product pages are inspected.
- Image requests may include the barcode found on a product page.

JPC receives normal HTTP connection information, including the client's IP address. No account,
API key, audio files, file paths or complete tag sets are sent by this plugin. There is no plugin
telemetry or separate intermediary service. The HTML cache is in memory only, limited to 48
responses, and cleared when the plugin is enabled. Picard's own networking and caching settings
also apply. Any lookup method can be disabled independently.

See [JPC's legal and privacy information](https://www.jpc.de/jpcng/home/static/-/page/rechtliches.html).
Public registry submission is subject to completion of the manual review and
test plan in [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md), including
review of third-party terms and documented residual risks.

## Network safeguards

All requests use Picard's normal network scheduler and its per-host rate control.
A lookup submits at most 24 requests per release (excluding redirects or internal
network retries). On HTTP 401/403 the lookup stops; HTTP 429/503 also pauses new
JPC lookups in this Picard session for at least 60 seconds. A request still
waiting after 120 seconds (including queue time) is canceled. Album removal and
plugin disable cancel the current lookup; late replies are ignored.
Response bodies larger than 2 MiB (HTML) or 20 MiB (images) are discarded after
receipt. Images with either dimension below 100 pixels or more than 25 million pixels are rejected before Picard processing. This
heuristic does not identify all JPC placeholder artwork; actual placeholder
responses still need verification.

## Picard compatibility

Picard 3.0.5 reconstructs metadata for preloaded images without `format_info`.
A JPC-only cover art filter restores the detected format before Picard's normal
processing, avoiding the encoding error without downloading the image twice.
The workaround is inactive when Picard already supplies format information.

## Tests

```sh
python -m unittest discover -s tests -v
```

The CI workflow checks Ruff linting and formatting, and validates the manifest with the official registry CLI, and checks locale files.

API documentation: https://github.com/metabrainz/picard/tree/master/docs/PLUGINSV3

License: GPL-2.0-or-later.
