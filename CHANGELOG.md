# Changelog

## 0.3.0 (unreleased)

First planned stable release of JPC Cover Art for MusicBrainz Picard 3.
Consolidates the development work through 0.2.6 and the subsequent opt-in artist matching improvement. Final acceptance is performed
on main before creating the stable version tag; no separate RC tag is planned.

### Cover art and settings

- EAN-13 and UPC-A lookup with check-digit validation.
- Lookup using a MusicBrainz JPC product URL relationship.
- Artist and album search with strict, relaxed and release-group matching.
  Release-group mode is an artist/title heuristic and may return another edition.
- Configurable requested image width (600, 1200 or 2400 px) and smaller-size fallback.
- Optional square-only filtering. Once a valid rectangular image is found,
  smaller variants of that barcode are skipped.
- Native Picard settings, English and German translations.
- Opt-in matching of known trailing JPC artist genre suffixes, e.g. Hour Glass (R&B).
  Title and edition checks remain unchanged; diagnostics include the compared artist names.

### Reliability and efficiency

- Uses Picard's asynchronous web service and normal provider queue.
- Bounded request count, response sizes, image dimensions and in-memory HTML cache.
- Cancellation and album-removal handling, request deadline and HTTP cooldown.
- Deduplicated product URLs; book-category links excluded from search results,
  likely music products prioritized within a six-product budget.
- Debug diagnostics for matching decisions and cache hits.
- JPC-specific compatibility workaround for missing format information in
  preloaded cover images; Picard handles resizing, conversion and storage.

### Verification and limitations

- 52 automated tests plus lint, formatting and official registry manifest validation
  passed on the 0.2.6 runtime baseline.
- Real Picard logs confirm the three lookup methods, strict matching, filtering,
  multiple albums, queued-request cancellation and fallback to other providers.
- The maintainer reported successful final settings and image storage tests,
  strict/relaxed and cross-edition group comparisons, reload, parallel loading
  and provider-priority checks. No new debug logs accompanied these reports.
- Positive strict searches with a genuinely absent barcode, successful smaller-size
  fallback, real placeholders, plugin disable mid-lookup and active-transfer
  cancellation remain unconfirmed in live use.
- One JPC image was queued but not processed in a multi-album run; the isolated
  retest succeeded and the maintainer reported a successful later parallel test.
  Root cause is unknown. See the [test report](docs/TEST_REPORT.md).
- No official JPC API or permission for public artwork redistribution is assumed.
  No artwork uploads or MusicBrainz edits are performed.
- Maintainer review, review of current third-party terms and crawler rules, and
  stable-release acceptance are required before registry submission. Intended
  use and residual legal uncertainty are documented; no express JPC permission
  has been obtained or is assumed.

See [README](README.md) for installation, configuration, privacy and limitations,
and [release checklist](docs/RELEASE_CHECKLIST.md) for the remaining gates.
