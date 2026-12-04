# Manual acceptance test report

## Scope and environment

- Date: 2026-12-04.
- Windows desktop, MusicBrainz Picard 3; target API checked against Picard 3.0.5. Exact installed Picard patch version was not captured in the supplied logs.
- JPC Cover Art development version 0.2.4 (reported test baseline; commit [de74ca7](https://github.com/chrober/picard-plugin-jpc-coverart/commit/de74ca7738a717775e082b8f8009955377b38427)). Exact installed plugin commit was not independently recorded.
- Source: manual debug logs supplied by the tester. No raw logs are included because they may contain credentials, file paths and other private information.
- Success means observed retrieval and Picard metadata processing, not a verified write to disk. Cached image responses are noted; timings are not cold-download benchmarks.

## Results

| Scenario | Observed result | Status |
| --- | --- | --- |
| EAN lookup: Strange Kind of Women – Made In Germany I: Live ([release](https://musicbrainz.org/release/0148cb95-6a59-4281-8964-c487bd0e3a74)) | EAN 0710347134121; 2400 × 2400 JPEG; Picard resized to 800 × 800 and processed all nine tracks | Pass |
| UPC normalization: 3 Inches of Blood – Advance and Vanquish; Alice in Chains – Dirt; Ancient Rites – Rubicon | UPC-A padded to 13 digits; matching 2400 × 2400 images received | Pass |
| Missing image: 4 Non Blondes – Bigger, Better, Faster, More! ([release](https://musicbrainz.org/release/18dbf0f3-7fe6-4f86-8623-a4d07b00b207)) | HTTP 404 at 2400, 1200, 600; strict search no match; fanart.tv supplied 1000 × 1000 artwork in follow-up run | Pass (failure/fallback path) |
| Square-only: Yann Tiersen – EUSA | 2400 × 2170, 1200 × 1085, 600 × 543 rejected; no format-info error | Pass |
| Square-only: Avantasia – The Metal Opera; Atrocity – Werk 80 II | 2400 × 2364 and 2400 × 2140 respectively; proportional smaller variants rejected; fanart.tv supplied art | Pass |
| Relationship lookup: Strange Kind of Women | Product 12922508 retrieved via MusicBrainz URL relationship; 2400 × 2400 cover found without direct barcode method; barcode present in release metadata | Pass |
| Strict search: same release | Six candidate product pages considered (one cached); correct CD selected over LP and unrelated products; image processed successfully | Pass |
| Release group search: same release | Correct CD selected using cached search and product HTML; image processed successfully | Pass (same edition) |
| No barcode: Artefact – Magic Spellcraft ([release](https://musicbrainz.org/release/c1fce7b3-9e4f-4b13-bc18-348d46042864)) | JPC search returned HTTP 404; Local Files supplied cover | Pass (failure/fallback path) |
| Concurrent albums | Six albums: five JPC covers, eight completed JPC tasks. Four-album failure-path run: fourteen completed tasks, all covers supplied by other providers | Pass |
| Remove albums mid-lookup | Four albums loaded; Avantasia and Atrocity – Werk 80 removed; tasks 132/133 canceled, nine other JPC tasks completed; remaining albums processed | Pass (queued requests; active HTTP transfer cancellation not separately demonstrated) |
| Processing compatibility | JPEG resizing/conversion and metadata assignment successful; former missing-format error absent in observed successful JPC processing | Pass |
| Native rate control | Approximately one second between requests to the same JPC host in observed logs | Pass |

## Representative observations

- Relationship lookup on the Strange Kind of Women CD: about 0.59 s including processing, image cached.
- Strict search: about 5.70 s including processing; first search page and five uncached product pages retrieved; image cached.
- Repeated group search: about 0.22 s including processing; no new HTML requests, image cached. The matching mode changed, so this is not a controlled benchmark.
- MusicBrainz HTTP 503 responses were retried by Picard and do not demonstrate JPC's cooldown behavior.
- All observed failed JPC lookups continued to later providers when those providers were enabled.

## Remaining manual checks

- Successful lookup for a release with a genuinely absent barcode.
- Relaxed mode, with an edition difference that strict mode rejects.
- Group mode choosing a different medium/edition; verify the returned artwork visually.
- Square-only disabled with a rectangular JPC image; all requested image widths and successful smaller-image fallback.
- Settings persistence after restart, restore defaults, English/German UI, all lookup methods disabled.
- Active HTTP transfer cancellation, plugin disable mid-request, timeout and server cooldown (prefer controlled/offline simulation over deliberate requests to trigger server limits).
- Actual JPC placeholder artwork and visual verification of cover suitability.
- Confirm human review and personal testing before registry submission. Clarify JPC usage terms.

## Changes after this baseline

Version 0.2.5 skips all remaining sizes of a valid non-square JPC cover when
square-only is enabled, adds matching diagnostics and prioritizes plausible URL
slugs when more than six product links compete for the request budget. These
changes were partially verified in the following 0.2.5 tests.

## Version 0.2.5 follow-up (2026-12-04)

- Multi-album run: 117 audio files, 13 releases, 35/35 registered JPC tasks completed. Seven JPC covers and five covers from subsequent providers were assigned to metadata; one JPC image (Abigor – Opus IV) was queued but no subsequent processing or metadata assignment was logged.
- Square-only optimization: four rectangular covers (Ablaze in Hatred – The Quietude Plains; Abscess – Tormented; Agathodaimon – Blacken the Angel; Agathodaimon – Chapter III) each required only one image request before search. Eight smaller-size requests were avoided relative to the previous strategy.
- Matching diagnostics: five searches, two with no product links and three with six product links each. Fifteen candidates rejected for artist mismatch or missing artist, three without usable product metadata. No search match in this run.
- Isolated retest of [Abigor – Opus IV](https://musicbrainz.org/release/1fd20c29-8234-418b-9efe-ce1e8e14f8b6): cached 394904-byte JPEG, 2400 × 2400; processed to 800 × 800 and assigned to metadata. The earlier omission did not reproduce. Cause remains unknown; monitor during RC testing rather than assume a fix.
- Two barcode-free Aethernaeum releases ([Wanderungen durch den Daemmerwald](https://musicbrainz.org/release/0ffbda6e-4c1b-444f-bcd3-2a79dfa280bf), [Zwischen zwei Welten](https://musicbrainz.org/release/9013f09d-2783-47d2-9b4c-e114231bcba0)): twelve candidate pages (eleven books, one movie), all rejected for missing usable music metadata. Both lookups continued successfully to other providers. All twelve product pages were served from the plugin's HTML cache; this test does not demonstrate twelve live product requests.

## Version 0.2.6 follow-up required

The search-only category filter now skips known book paths before applying the
six-product budget and ranks likely artist/title slugs, then music categories
above unknown and movie categories. Unknown categories and movie links remain
eligible; direct URL relationships are unchanged. Re-test the two Aethernaeum
releases and a known successful search. The exact number of remaining candidates
depends on the full search HTML; the earlier logs only show the six selected
links per search. Successful lookup without a barcode, relaxed matching,
cross-edition group matching and settings persistence remain open.
