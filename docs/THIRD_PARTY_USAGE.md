# Third-party usage notes

Review date: 2026-12-04.

## Intended use and decision

The project is intended for personal music collections. Its GPL license applies
to the software, not third-party content. No artwork is included or redistributed
by the plugin, no central product database is maintained, and requests are made
directly from the user's Picard installation. Commercial data extraction,
systematic harvesting and redistribution of artwork are outside the intended use.

The maintainer has elected not to contact JPC to request express permission.
No such permission has been obtained. This decision does not establish that
permission is unnecessary in every jurisdiction or for every use.

[JPC's public legal information](https://www.jpc.de/jpcng/home/static/-/page/rechtliches.html)
was considered in the preceding review, including the commercial text and data
mining reservation. The project does not perform AI training, but that does not
resolve copyright, database rights, contractual or other third-party rights
questions. Local private-copy exceptions may apply subject to their conditions.
Public accessibility alone is not a license. This note is not legal advice.

## Crawler policy review

Based on the maintainer-supplied copy of jpc.de's robots.txt on 2026-12-04,
the general User-agent: * group excludes various account, checkout, internal
service and other paths. It does not list a matching exclusion for the ordinary
search and music product URLs used in the live tests:

| Example path on www.jpc.de | General-group observation |
| --- | --- |
| `/s/strange+kind+of+women+made+in+germany+i%3A+live` | No matching Disallow in supplied text |
| `/jpcng/poprock/detail/-/art/strange-kind-of-women-made-in-germany-i-live/hnum/12922508` | No matching Disallow in supplied text |

Named crawlers have separate rules; their permissions do not transfer to Picard
or this plugin. This assessment concerns the example paths under the general
group, not every possible linked product URL or redirect.

The image endpoint uses a different host, `media1.jpc.de`. On 2026-12-04
the maintainer retrieved [its robots.txt](https://media1.jpc.de/robots.txt)
using curl: HTTP 200 OK, server Date 18:24:04 GMT, Content-Type text/plain,
Last-Modified 2026-11-24 08:57:16 GMT. The supplied body contains the same
rules as the earlier main-domain copy. No redirect was shown. Response
cookies are intentionally omitted from this record.

| Example path on media1.jpc.de | General-group observation |
| --- | --- |
| `/image/w600/front/0/0710347134121.jpg` | No matching Disallow in supplied text |
| `/image/w1200/front/0/0710347134121.jpg` | No matching Disallow in supplied text |
| `/image/w2400/front/0/0710347134121.jpg` | No matching Disallow in supplied text |

Both assessments are based on maintainer-supplied responses, not independent
live retrieval by the review tool. No conflict with the ordinary search,
music product or front-image example paths was identified under the general
crawler group as of the review date.

Under [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html), robots rules
are service-specific and are not access authorization. The current plugin does
not fetch or enforce robots.txt at runtime. No special crawler identity is
claimed. Changes to crawler rules or access restrictions should be evaluated
before continued use; do not bypass blocks or impersonate another crawler.

## Existing safeguards

The plugin uses Picard's network scheduler and user-initiated album lookups,
deduplicates product links and image variants, inspects at most six search
product pages, caches up to 48 successful HTML responses in memory, and limits
submitted requests to 24 per release lookup (excluding network-internal retries
or redirects). It stops the current lookup on HTTP 401/403 and applies a
60-second session cooldown on HTTP 429/503. These measures reduce unnecessary
traffic but do not constitute a legal safe harbor or a global traffic limit.

## Remaining review

The initial host-specific crawler review is complete as of 2026-12-04.
Recheck public terms and crawler rules if they change or become stale before
stable release; investigate and document any conflicting rule.
Do not infer authorization from comparable tools, lack of known complaints,
or a successful HTTP response. Review and respond to any documented rights or
access concerns. A qualified legal review remains an option without contacting JPC.
