# Manual acceptance test report

## Scope and environment

- Dates: 2026-12-04 and 2026-12-09.
- Windows desktop, MusicBrainz Picard 3; target API checked against Picard 3.0.5. Exact installed Picard patch version was not captured in the supplied logs.
- JPC Cover Art development version 0.2.4 (reported test baseline; commit [de74ca7](https://github.com/chrober/picard-plugin-jpc-coverart/commit/de74ca7738a717775e082b8f8009955377b38427)). Exact installed plugin commit was not independently recorded.
- Source: manual debug logs supplied by the tester. No raw logs are included because they may contain credentials, file paths and other private information.
- For the original debug-log runs, success means observed retrieval and Picard metadata processing, not a verified write to disk. The later maintainer-reported saving test is recorded separately below. Cached image responses are noted; timings are not cold-download benchmarks.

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
- Successful smaller-image fallback (offline tests cover this; no live positive example confirmed).
- Active HTTP transfer cancellation, plugin disable mid-request, timeout and server cooldown (prefer controlled/offline simulation over deliberate requests to trigger server limits).
- Actual JPC placeholder artwork and visual verification of cover suitability.
- Confirm human review and personal testing before registry submission. Review current third-party terms and host-specific crawler rules as described in [THIRD_PARTY_USAGE.md](THIRD_PARTY_USAGE.md).

## Changes after this baseline

Version 0.2.5 skips all remaining sizes of a valid non-square JPC cover when
square-only is enabled, adds matching diagnostics and prioritizes plausible URL
slugs when more than six product links compete for the request budget. These
changes were partially verified in the following 0.2.5 tests.

## Version 0.2.5 follow-up (2026-12-04)

- Multi-album run: 117 audio files, 13 releases, 35/35 registered JPC tasks completed. Seven JPC covers and five covers from subsequent providers were assigned to metadata; one JPC image (Abigor – Opus IV) was queued but no subsequent processing or metadata assignment was logged.
- Square-only optimization: four rectangular covers (Ablaze in Hatred – The Quietude Plains; Abscess – Tormented; Agathodaimon – Blacken the Angel; Agathodaimon – Chapter III) each required only one image request before search. Eight smaller-size requests were avoided relative to the previous strategy.
- Matching diagnostics: five searches, two with no product links and three with six product links each. Fifteen candidates rejected for artist mismatch or missing artist, three without usable product metadata. No search match in this run.
- Isolated retest of [Abigor – Opus IV](https://musicbrainz.org/release/1fd20c29-8234-418b-9efe-ce1e8e14f8b6): cached 394904-byte JPEG, 2400 × 2400; processed to 800 × 800 and assigned to metadata. The earlier omission did not reproduce. Cause remains unknown; monitor during final acceptance rather than assume a fix.
- Two barcode-free Aethernaeum releases ([Wanderungen durch den Daemmerwald](https://musicbrainz.org/release/0ffbda6e-4c1b-444f-bcd3-2a79dfa280bf), [Zwischen zwei Welten](https://musicbrainz.org/release/9013f09d-2783-47d2-9b4c-e114231bcba0)): twelve candidate pages (eleven books, one movie), all rejected for missing usable music metadata. Both lookups continued successfully to other providers. All twelve product pages were served from the plugin's HTML cache; this test does not demonstrate twelve live product requests.

## Version 0.2.6 follow-up (2026-12-04)

- Aethernaeum: the two barcode-free releases were reloaded. Each search selected one product instead of six: a score for Wanderungen durch den Daemmerwald and a movie for Zwischen zwei Welten. Both were rejected. No book product pages were requested; fanart.tv and Cover Art Archive provided the respective covers.
- Across these two searches, selected product pages decreased from twelve to two (83.3%). This is a comparison of selected candidates, not a cold-download timing comparison: the 0.2.5 product pages came from the plugin cache.
- A repeat with the direct barcode and relationship lookup methods bypassed confirmed the strict search path on the Strange Kind of Women CD. Six products were considered. Product 12922508 received score 19 with matching format, medium count, track count, year, label and track sequence; the LP was rejected for title mismatch, three other candidates for artist mismatch, and one lacked usable product metadata. The 2400 × 2400 cached JPEG was processed and assigned to metadata.
- All eight registered JPC request tasks in the final three-release run completed. The two Aethernaeum searches used cached HTML and continued to the next provider.
- CI on [07fbade](https://github.com/chrober/picard-plugin-jpc-coverart/commit/07fbade9663fcac0d09f990ecb6401e018e318a5): [52 tests, compilation, Ruff lint and formatting, official registry manifest validation passed](https://github.com/chrober/picard-plugin-jpc-coverart/actions/runs/47348296332).

## Final acceptance scope

The original runtime baseline for v0.3.0 preparation was 0.2.6; see the later artist suffix regression for the narrowly scoped subsequent change. Final acceptance is
performed on main without a separate RC tag. The live checks above do not yet
constitute full stable-release acceptance. See [FINAL_TEST_PLAN.md](FINAL_TEST_PLAN.md).
The precise installed Picard patch version and exact installed plugin revision
remain unrecorded in the supplied logs.

An AI-assisted source review against Picard release-3.0.5 confirmed that
PluginApi.web_service exposes the actual WebService and that the provider
uses the documented asynchronous WAIT/next_in_queue contract, task API and
post-removal hook. This is not a human code-review sign-off.

Lifecycle scenario reviewed: reloading the same album while an
asynchronous lookup is pending. Picard Album.load clears pending tasks, whereas
the plugin checks album object identity. A stale lookup could potentially survive
a reload; this has not been demonstrated in the logs and no fix is claimed.
The maintainer subsequently reported a successful reload test (see below),
without new logs confirming request timing or task completion. Do not assume
the earlier Opus IV processing omission shares this cause.

No further search-ranking changes are planned for this release. The remaining
manual checks listed above and the maintainer's personal review remain open.
The maintainer has elected not to request express JPC permission. No such permission has been obtained; see [third-party usage notes](THIRD_PARTY_USAGE.md).

## Final acceptance: settings and image storage (2026-12-04)

The maintainer reported successful completion of test blocks 1 and 2 in
[FINAL_TEST_PLAN.md](FINAL_TEST_PLAN.md): settings/persistence and image widths,
rectangular image acceptance with square-only off, and local saving. This is
a block-level manual confirmation, not a new debug-log analysis. Individual
measurements, installed Picard patch version, exact plugin revision and whether
optional controls or external image saving were exercised were not supplied.
Successful smaller-size fallback remains separately unconfirmed in live use.

## Final acceptance: matching strategies (2026-12-09)

The maintainer reported successful testing following the proposed strict versus
relaxed comparison for Alice in Chains – Dirt (2001 CD, release
27e080ab-ceb7-4a85-80b8-d7315ab67021) and the strict, relaxed and group comparison
for the 2022 Digital Media release (e83ad027-db6b-4dc8-aaa5-866a00d1e17f).
This is a manual confirmation of the proposed comparison tests; no new debug
logs, candidate scores or selected product IDs were supplied. A positive live
strict search with a genuinely absent barcode remains unconfirmed.

## Final acceptance: lifecycle and provider priority (2026-12-09)

The maintainer reported successful completion of the requested checks:

- Reloading Strange Kind of Women – Made In Germany I: Live during a search.
- Parallel loading of Abigor – Opus IV, Nachthymnen, Orkblut, Alice in Chains –
  Dirt and 4 Non Blondes – Bigger, Better, Faster, More!, including provider fallback.
- Earlier-provider priority with a front cover supplied by Cover Art Archive.

This is a manual confirmation of the proposed test block, not a new debug-log
analysis. Exact request timing, task completion counts and per-album provider
results were not independently recorded. The earlier Opus IV omission was not
reported again; its root cause remains unknown. Disabling the plugin mid-lookup,
active-transfer cancellation, a successful smaller-image fallback, a genuinely
barcode-free positive strict lookup and real placeholder responses remain
unconfirmed in live use. Controlled offline tests are preferred for network
failure paths. The maintainer's personal source review and explicit assessment
of remaining unexercised cases are still required before stable release.

## Artist genre suffix regression (2026-12-14)

Hour Glass – Power of Love (2a5117d5-6ecf-4b24-ae2f-1de7232388ce):
all three barcode image sizes returned HTTP 404 for 0077779882625. Group
search selected six products including JPC 9731331 and 9692782, both rejected
for artist mismatch. Their public listings display Hour Glass (R&B); the raw
JSON-LD artist value was not independently verified. CAA provided a 496 × 496
cover. The new opt-in suffix matching option is intended to address this
case without changing default matching or edition safeguards. New offline
regressions passed on the updated runtime: [56 tests, lint, formatting and
registry validation](https://github.com/chrober/picard-plugin-jpc-coverart/actions/runs/49332842607)
on commit f81b82e.

Follow-up live test on 2026-12-14: the original barcode still returned 404
at all three widths. The search and six product pages were cached. Both
relevant candidates logged the parsed artist 'Hour Glass (R&B)' matching
'Hour Glass' after the opt-in exception, and were eligible in group mode.
Unrelated artists were rejected. Product 9731331 was selected; its image
barcode 0821229000158 yielded a 469059-byte, 2400 × 2400 JPEG, processed to
800 × 800 and assigned to metadata for all 18 MP3 files. All four JPC
request tasks completed. From first JPC task to metadata assignment: 3.17 s
(including the failed barcode requests, cached search and image processing).
A MusicBrainz 503 before the lookup recovered via Picard's retry. No further
cover provider was invoked in the supplied log. The parsed-name diagnosis
and positive opt-in behavior are confirmed. The updated opt-out behavior,
settings persistence and default restoration remain automated-tested rather
than separately verified in this live log. Actual disk writes and visual
cover suitability are not established by the log.
