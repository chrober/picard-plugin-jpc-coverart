# Final acceptance plan for v0.3.0

Test the current main branch. Record the installed Picard version, tested
plugin revision if available, settings, release MBID, outcome and relevant
sanitized log lines. The public author is Christoph O'Bermair.

The three lookup methods, positive strict matching, rectangular rejection,
missing-image fallback, search category filtering, queued cancellation and
provider interoperability already have manual evidence in TEST_REPORT.md.
Do not repeat the whole test matrix for a narrowly scoped change; retest changed behavior.

## 1. Settings and persistence (no JPC traffic required)

Status: maintainer reported successful completion on 2026-12-04.

- Update the plugin from main, restart Picard, and inspect its information.
- In Options > Cover Art > JPC set width 1200, square-only on, barcode and
  relationship lookup off, search on and relaxed matching. Save, reopen,
  restart Picard and verify all values persisted.
- Switch search off: the matching dropdown should be disabled; save and
  reopen. With all three methods off, JPC should not make requests when an
  album is reloaded (other providers may run).
- Use Picard's restore-defaults control for the JPC options page, if offered:
  width 2400, square-only off, all three methods on, strict matching, genre suffix matching off.
- Inspect the JPC options in English and German after changing Picard's
  language as needed. Verify readable labels, no grayed-out page, no errors.
  Restore the preferred language.

## 2. Image sizes and local saving

Status: maintainer reported successful completion on 2026-12-04. Optional
subcases and smaller-size fallback have no separate confirmation.

Temporarily put JPC first and disable other cover art providers for isolated
positive/negative checks. Use disposable copies of local audio files for
any actual saving test. Clear or reload album results between attempts.

- Strange Kind of Women – Made In Germany I: Live, CD
  (0148cb95-6a59-4281-8964-c487bd0e3a74, EAN 0710347134121):
  barcode only, width 600, then 1200. Confirm the respective requested
  /w600/ and /w1200/ URLs and accepted cover. Width 2400 already passed.
  Picard's post-processing may change the final dimensions.
- Yann Tiersen – EUSA (EAN 5051083108171): barcode only, width 2400,
  square-only off. Use the same edition as the prior rectangular test.
  Expected: rectangular image accepted and processed without missing
  format information. If no longer available, record the changed response.
- Save one disposable tagged file with a valid cover and reload it without
  fetching a new cover; verify the embedded artwork. Verify cover.jpg if
  external image saving is enabled. Do not overwrite the original library
  or upload artwork to a public service.
- A successful smaller-size fallback remains an offline-tested case unless
  a naturally occurring missing-large/available-small example is found.

## 3. Search matching

Status: maintainer reported successful completion of the proposed Alice in Chains
comparison tests on 2026-12-09. No new debug logs were supplied. A positive
strict lookup for a genuinely barcode-free release remains unconfirmed in live use.

For all search checks: barcode and relationship lookup off, search on,
square-only off, width 600. Disable other providers to isolate JPC.

- Find a real MusicBrainz release with an absent barcode and a same-format
  JPC listing with identical artist/title. Try strict; if sufficient edition
  evidence is present it should succeed. A negative result due to missing
  evidence is not a failure. Do not edit MusicBrainz or remove a valid barcode
  just to fabricate a test case.
- For relaxed matching, use a real edition with identical normalized artist
  and title, same or unknown format, no known conflicting barcode, and a
  differing year/label/track count or insufficient strict evidence. Run strict
  first, then relaxed on the same release. Inspect the logged rejection and
  eligible score, and visually verify the selected image. Relaxed still
  rejects known barcode and format conflicts. A tied best score remains
  ambiguous.
- For cross-edition group matching, select a real Digital Media release for
  an album with a matching artist/title CD product at JPC. Try strict then
  group. Strict must reject the CD if the formats differ; group may select it.
  Verify artwork visually. Group matching is not a MusicBrainz ID lookup.
- The known Strange Kind of Women CD is a useful positive control but it
  has a barcode and cannot prove barcode-free or cross-edition matching.
  Record unavailable or unsuitable fixtures as not tested, not as passed.

### Suggested concrete fixtures for relaxed and group matching

Public listings were checked on 2026-12-04. These are candidate fixtures,
not results of running the plugin.

- Relaxed: [Alice in Chains – Dirt, European 2001 CD](https://musicbrainz.org/release/27e080ab-ceb7-4a85-80b8-d7315ab67021)
  has barcode 5099747233029; [JPC CD 3944705](https://www.jpc.de/jpcng/poprock/detail/-/art/Alice-In-Chains-Dirt/hnum/3944705)
  lists the same barcode, CD format and a 1992 release date. Expect strict
  rejection and relaxed eligibility if the search returns this product and
  its structured metadata is usable. Check for ambiguity.
- Group: [Alice in Chains – Dirt, 2022 Digital Media](https://musicbrainz.org/release/e83ad027-db6b-4dc8-aaa5-866a00d1e17f),
  barcode 074645247526; compare with the same JPC CD. Expect strict/relaxed
  rejection of that CD (barcode and format differ) and group eligibility
  if artist/title match exactly. Check the actual selected product.
- A genuinely barcode-free, successful strict fixture is still needed.

### Regression: Hour Glass – Power of Love (2026-12-14)

[MusicBrainz release](https://musicbrainz.org/release/2a5117d5-6ecf-4b24-ae2f-1de7232388ce).
JPC products 9731331 (CD) and 9692782 (LP) are displayed as Hour Glass (R&B).
Prior logs showed barcode HTTP 404 and artist mismatch in group mode.
Status: positive opt-in regression passed on 2026-12-14. The new debug log
confirms the parsed artist name Hour Glass (R&B), both products eligible,
product 9731331 selected and a 2400 × 2400 JPEG assigned to all 18 files.
See [TEST_REPORT.md](TEST_REPORT.md). Opt-out after update, persistence and
restore-defaults have automated coverage but were not separately verified live.

Use search only, group matching, square-only off and JPC first (or alone).
With Ignore JPC artist genre suffixes off, expect the original rejection.
Turn it on, save, reload: if the structured artist name has the known suffix
and title matches, expect eligibility and a cover if the image is available.
Check the new artist diagnostic and visually verify the cover. Strict and
relaxed still reject a different barcode. Reopen options to confirm persistence;
restore defaults and verify the option is off.

## 4. Lifecycle and fallback

Status: on 2026-12-09 the maintainer reported success for the requested reload,
parallel-album and earlier-provider priority checks (4a–4c). No new logs were
supplied. Plugin disable during an active lookup and active HTTP transfer
cancellation were not separately confirmed.

- With search-only enabled and cache cleared by restarting Picard, load a
  known search release and reload the same album while a JPC request is
  pending, if Picard allows it. Check final artwork, task completion, absence
  of unknown-task warnings and no stuck queue. If Picard refuses the reload
  or the lookup finishes first, the scenario was not exercised.
- Disable the JPC plugin while a search is pending, if supported by the UI.
  Check that the lookup stops and Picard remains responsive, with no late
  JPC artwork assignment. If it cannot be exercised, record that limitation.
- With all lookup methods restored, JPC first and other providers enabled,
  load a small group of previously tested albums including Abigor – Opus IV.
  Confirm each queued JPC image is processed or explicitly rejected, and
  each album finishes. Watch for the earlier unreproduced processing omission.
- Restore normal provider ordering and verify an earlier successful front
  provider prevents a JPC lookup.

Do not intentionally provoke server throttling, send bulk requests, or
simulate a server outage against the live service. Timeouts, cooldowns and
unavailable responses can be verified using controlled offline tests.
Actual placeholder behavior and active transfer cancellation are not yet
confirmed by live evidence.

## 5. Release gates outside Picard

- Initial crawler-policy check completed on 2026-12-04: maintainer-supplied
  main-domain rules and image-host HTTP 200 response show no matching
  exclusion for the ordinary example lookup paths under User-agent: *.
  See [THIRD_PARTY_USAGE.md](THIRD_PARTY_USAGE.md). Confirm the review is
  still current before release. No express permission is requested or assumed.
- Personally review the source and verify the tested behavior. See
  RELEASE_CHECKLIST.md and the MetaBrainz AI-use policy.
- Resolve failures or explicitly assess remaining unexercised cases before
  declaring stable acceptance. Only then create v0.3.0 and prepare registry
  submission. No separate RC tag is necessary.
