# Release and registry readiness

Target: a stable, personally reviewed Picard 3 plugin, registered as a community plugin using semantic version tags.

## Stable release preparation

- [x] Establish the tested runtime baseline 0.2.6 (commit 07fbade).
- [x] Verify the positive opt-in artist genre suffix change in Picard using the Hour Glass regression in [FINAL_TEST_PLAN.md](FINAL_TEST_PLAN.md).
- [x] Verify CI on the updated runtime: 56 tests, Ruff lint/format and official manifest validation ([run 49332842607](https://github.com/chrober/picard-plugin-jpc-coverart/actions/runs/49332842607)).
- [ ] Confirm the new setting remains off by default and persists in Picard, if not already checked manually.
- [x] Record live tests of barcode, relationship and strict artist/album lookups, including provider fallback and album removal.
- [x] Record the successful regression of the search category filter.
- [x] Verify the 0.2.6 CI run: 52 tests, Ruff lint/format and official manifest validation.
- [x] Prepare release notes and document the outstanding checks.
- [x] Set the public author name to Christoph O'Bermair; retain chrober as maintainer identifier.
- [x] Prepare the [focused manual test plan](FINAL_TEST_PLAN.md).
- [ ] Verify CI on the final release commit.
- [ ] Complete the remaining release gates below before tagging `v0.3.0`.

Final acceptance is performed on main; no separate release candidate tag is
planned. Do not interpret the AI-assisted source review as the maintainer's
personal review.

## Before a stable release or registry submission

- [ ] Personally review all AI-assisted code, including asynchronous request lifecycle and error paths.
- [x] Record maintainer confirmation of the requested settings, image storage, matching comparisons, reload, parallel loading and provider priority checks (see [test report](TEST_REPORT.md)).
- [ ] Record the actual Picard version and tested revision if available, and assess remaining unexercised cases explicitly rather than treating them as passed.
- [x] Document the intended personal-collection use, lack of express JPC permission, existing safeguards and residual third-party rights risks in the [usage notes](THIRD_PARTY_USAGE.md), README and manifest.
- [x] Record the 2026-12-04 review of public terms and supplied host-specific robots.txt rules, including the HTTP 200 image-host response. No matching exclusion was identified for the ordinary example lookup paths. The maintainer has elected not to request express permission. This is not a finding of legal authorization.
- [ ] Before stable release, confirm the recorded third-party review is still current and assess residual rights and access risks; address any changed or conflicting rules.
- [ ] Verify actual JPC search results and product JSON-LD (including no-result and malformed responses).
- [ ] Verify missing images and placeholder responses.
- [ ] Audit HTTP errors, timeouts, cancellation, album removal, reload of an in-progress album, plugin disable and request volume.
- [x] Repeat parallel loading including Opus IV; maintainer reported success on 2026-12-09. Root cause of the earlier omission remains unknown; investigate if it recurs.
- [ ] Run the official manifest validator and all CI checks.

## Manual acceptance matrix

Record Picard version, OS, commit, test release/MBID, expected and actual result.
See [TEST_REPORT.md](TEST_REPORT.md) for completed live tests and [FINAL_TEST_PLAN.md](FINAL_TEST_PLAN.md) for the remaining focused tests.

| Case | Expected |
| --- | --- |
| Valid EAN / UPC | Correct cover, no further lookup after success |
| Missing EAN, JPC relation | Correct edition from product URL |
| Missing EAN and relation | Search result accepted only under selected matching rules |
| Wrong edition or ambiguous strict search | No cover from this method |
| Digital release, group mode | Matching album artwork may come from another edition |
| Missing large image | Smaller candidate tried |
| Square-only on/off | Rectangular JPC cover rejected/allowed |
| EUSA rectangular example | No missing-format error in either mode |
| Existing front from earlier provider | No unnecessary JPC request |
| All methods off | JPC skipped |
| Settings reopen / restart / restore defaults | Correct values, no disabled options page |
| English / German UI | All labels readable, translations consistent |
| Album removed or network cancelled | No stuck queue, exception or unwanted request |
| Reload the same album mid-lookup | No stale cover assignment, unknown task completion or stuck provider queue; latest load completes |
| JPC unavailable | Other providers can continue |

## Registry submission

- [ ] Disclose AI assistance in the PR and confirm the human review and personal testing.
- [ ] Confirm the README and manifest describe only implemented behavior.
- [ ] Tag the reviewed commit using semantic versioning.
- [ ] Fork [picard-plugins-registry](https://github.com/metabrainz/picard-plugins-registry).
- [ ] Generate the entry using the official registry CLI (do not hand-edit plugins.toml).
- [ ] Validate the registry and open a one-plugin PR with community trust and coverart category.

See [Plugin Submission Guide](https://github.com/metabrainz/picard-plugins-registry/blob/main/PLUGIN_SUBMISSION.md)
and [MetaBrainz AI use policy](https://github.com/metabrainz/guidelines/blob/master/README.md#ai-use-policy).
