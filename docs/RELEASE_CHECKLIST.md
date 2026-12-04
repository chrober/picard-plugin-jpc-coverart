# Release and registry readiness

Target: a stable, personally reviewed Picard 3 plugin, registered as a community plugin using semantic version tags.

## Before tagging

- [ ] Personally review all AI-assisted code, including asynchronous request lifecycle and error paths.
- [ ] Test against a real Picard installation, not only the mock API.
- [ ] Confirm JPC permits the intended automated requests and local cover use; document any conditions or limits.
- [ ] Verify actual JPC search results and product JSON-LD (including no-result and malformed responses).
- [ ] Verify missing images and placeholder responses.
- [ ] Audit HTTP errors, timeouts, cancellation, album removal, plugin disable and request volume.
- [ ] Run the official manifest validator and all CI checks.

## Manual acceptance matrix

Record Picard version, OS, commit, test release/MBID, expected and actual result.
See [TEST_REPORT.md](TEST_REPORT.md) for the initial live test results. Re-test changed behavior on the current development version.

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
