"""Conservative JPC product parsing and edition matching (no network I/O)."""

from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import quote_plus, unquote, urljoin, urlsplit

from .barcode import normalize_barcode

BASE = "https://www.jpc.de"
MAX_PRODUCTS = 6
DEFAULTS = {
    "barcode_lookup": True,
    "url_lookup": True,
    "search_lookup": True,
    "matching": "strict",
    "square_only": False,
    "ignore_artist_genre_suffix": False,
}
MODES = ("strict", "relaxed", "group")


def normalized(value):
    return " ".join(
        re.findall(r"\w+", unicodedata.normalize("NFKC", str(value or "")).casefold())
    )


# Deliberately narrow allowlist, not arbitrary parenthetical disambiguation.
_ARTIST_GENRE_SUFFIX = re.compile(
    r"\s+\((?:r\s*&\s*b|jazz|rock|pop|blues|soul|funk|metal)\)\s*$",
    re.IGNORECASE,
)


def artist_matches(wanted, candidate, ignore_artist_genre_suffix=False):
    """Compare names, optionally ignoring one known suffix on the JPC side."""
    name = normalized(wanted)
    if not name:
        return False
    if name == normalized(candidate):
        return True
    if not ignore_artist_genre_suffix or not isinstance(candidate, str):
        return False
    base = _ARTIST_GENRE_SUFFIX.sub("", candidate, count=1)
    return name == normalized(base)


def many(value):
    return value if isinstance(value, list) else [value] if value is not None else []


def product_url(value):
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(urljoin(BASE, value))
    except ValueError:
        return None
    if (
        parts.scheme not in ("http", "https")
        or parts.netloc.lower() not in ("jpc.de", "www.jpc.de")
        or not re.search(r"/hnum/\d+/?$", parts.path)
    ):
        return None
    # Reject dot segments and encoded path delimiters before reconstructing URLs.
    if any(segment in (".", "..") for segment in parts.path.split("/")) or re.search(
        r"%2f|%5c|%2e|\\", parts.path, re.I
    ):
        return None
    return BASE + parts.path.rstrip("/")


def unique_products(urls, limit=MAX_PRODUCTS):
    """Deduplicate by JPC product number, not by the human-readable URL slug."""
    result = {}
    for url in urls:
        if url:
            sku = url.rsplit("/", 1)[-1]
            result.setdefault(sku, url)
            if limit is not None and len(result) >= limit:
                break
    return list(result.values())


def relationship_urls(release):
    urls = []
    for rel in many((release or {}).get("relations")):
        if not isinstance(rel, dict) or rel.get("target-type") != "url":
            continue
        target = rel.get("url")
        if isinstance(target, dict):
            urls.append(product_url(target.get("resource")))
    return unique_products(urls)


def search_url(artist, title):
    return BASE + "/s/" + quote_plus(f"{artist} {title}".strip().lower())


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.nodes = []
        self.text = []
        self._json = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            url = product_url(attrs.get("href"))
            if url and url not in self.links:
                self.links.append(url)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._json = []

    def handle_data(self, data):
        if self._json is not None:
            self._json.append(data)
        elif data.strip():
            self.text.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "script" and self._json is not None:
            try:
                self.nodes.extend(many(json.loads("".join(self._json))))
            except (ValueError, TypeError):
                pass
            self._json = None


def product_category(url):
    """Recognize the storefront category in canonical and short product paths."""
    parts = urlsplit(url).path.strip("/").split("/")
    if parts and parts[0].lower() == "jpcng":
        parts = parts[1:]
    return parts[0].lower() if len(parts) > 1 and parts[1] == "detail" else ""


def search_results(html, artist="", title=""):
    """Exclude books and prioritize plausible music links before the request limit.

    Unknown categories and movie links remain eligible (e.g. music DVDs).
    Slugs and categories are ranking hints, not edition evidence.
    """
    products = unique_products(
        (url for url in Page(html).links if product_category(url) != "books"),
        limit=None,
    )
    artist_words = set(normalized(artist).split())
    title_words = set(normalized(title).split())

    def priority(url):
        slug = url.rsplit("/hnum/", 1)[0].rsplit("/", 1)[-1]
        words = set(normalized(unquote(slug)).split())
        likely = bool(
            artist_words
            and title_words
            and artist_words <= words
            and title_words <= words
        )
        category = product_category(url)
        category_rank = (
            2
            if category in ("poprock", "jazz", "classic")
            else 0
            if category == "movie"
            else 1
        )
        return likely, category_rank

    # Preserve page order for equally ranked links. Strong slug matches take
    # precedence even in unknown or movie categories.
    return sorted(products, key=priority, reverse=True)[:MAX_PRODUCTS]


def field(text, label):
    match = re.search(r"(?:^|\n)" + re.escape(label) + r"\s*:\s*([^\n]+)", text, re.I)
    return match.group(1).strip() if match else ""


def format_key(value):
    value = normalized(value)
    formats = set()
    for key, pattern in (
        ("digital", r"\b(?:digital|download)\b"),
        ("sacd", r"\bsacds?\b"),
        ("bluray", r"\bblu ray\b"),
        ("dvd", r"\bdvds?\b"),
        ("vinyl", r"\b(?:vinyl|lps?)\b"),
        ("cd", r"\bcds?\b"),
        ("cassette", r"\bcassettes?\b"),
    ):
        if re.search(pattern, value):
            formats.add(key)
    return next(iter(formats)) if len(formats) == 1 else "mixed" if formats else ""


def parse_product(html, url):
    page = Page(html)
    sku = re.search(r"/hnum/(\d+)", url)
    if not sku:
        return None
    nodes = list(page.nodes)
    for node in nodes:
        if isinstance(node, dict):
            nodes.extend(many(node.get("@graph")))
    for node in nodes:
        if not isinstance(node, dict) or "Product" not in many(node.get("@type")):
            continue
        if str(node.get("sku")) != sku[1]:
            continue
        for album in many(node.get("subjectOf")):
            if not isinstance(album, dict) or "MusicAlbum" not in many(
                album.get("@type")
            ):
                continue
            artists = [
                a["name"]
                for a in many(album.get("byArtist"))
                if isinstance(a, dict)
                and isinstance(a.get("name"), str)
                and a["name"].strip()
            ]
            raw_tracks = many(album.get("track"))
            tracks = [
                t["name"]
                for t in raw_tracks
                if isinstance(t, dict)
                and isinstance(t.get("name"), str)
                and t["name"].strip()
            ]
            if len(tracks) != len(raw_tracks):
                tracks = []
            text = "\n".join(page.text)
            category = str(node.get("category") or "")
            disc_counts = {
                int(n)
                for n in re.findall(r"(?:Disk|Disc)\s+\d+\s+von\s+(\d+)", text, re.I)
            }
            count = next(iter(disc_counts)) if len(disc_counts) == 1 else None
            # A bare category (e.g. CD) does not establish a medium count.
            if count is None:
                explicit_count = re.fullmatch(
                    r"(\d+)\s+(?:CDs?|LPs?|DVDs?|SACDs?|Blu-rays?)", category, re.I
                )
                if explicit_count:
                    count = int(explicit_count[1])
            date = field(text, "Erscheinungstermin")
            year = re.search(r"\b(\d{4})\b", date)
            # datePublished in JPC JSON-LD can be a page timestamp. Use explicit release date only.
            barcode = normalize_barcode(
                node.get("gtin") or node.get("gtin13") or node.get("gtin12")
            )
            image = node.get("image") or album.get("image")
            # Only accept a known JPC front-cover URL for the selected product.
            match = (
                re.fullmatch(
                    r"https://media1\.jpc\.de/image/w\d+/front/0/(\d{12,13})\.jpg",
                    image or "",
                )
                if isinstance(image, str)
                else None
            )
            image_code = normalize_barcode(match[1]) if match else None
            if not image_code or (barcode and barcode != image_code):
                continue
            title = album.get("name") or node.get("name")
            if not isinstance(title, str) or not title.strip() or not artists:
                continue
            return dict(
                url=url,
                title=title,
                artist=" & ".join(artists),
                barcode=barcode or image_code,
                format=format_key(category),
                discs=count,
                tracks=tracks,
                track_count=album.get("numTracks") or len(tracks) or None,
                year=year[0] if year else "",
                label=field(text, "Label"),
                catno=field(text, "Katalognummer"),
            )
    return None


def release_facts(metadata, release):
    release = release or {}
    media = release.get("media") or []
    formats = {format_key(m.get("format")) for m in media}
    tracks = [
        t.get("title") or (t.get("recording") or {}).get("title") or ""
        for m in media
        for t in m.get("tracks", [])
    ]
    labels = release.get("label-info") or []
    label = (
        (labels[0].get("label") or {}).get("name") if labels else ""
    ) or metadata.get("label")
    catno = (labels[0].get("catalog-number") if labels else "") or metadata.get(
        "catalognumber"
    )
    return dict(
        artist=metadata.get("albumartist"),
        title=metadata.get("album"),
        barcode=normalize_barcode(metadata.get("barcode")),
        format=next(iter(formats))
        if len(formats) == 1
        else format_key(metadata.get("media"))
        if not media
        else "mixed",
        discs=len(media) or None,
        tracks=tracks,
        track_count=len(tracks) or None,
        year=str(release.get("date") or metadata.get("date") or "")[:4],
        label=label,
        catno=catno,
    )


def match_score(
    wanted, candidate, mode, debug=None, *, ignore_artist_genre_suffix=False
):
    def report(reason):
        if debug:
            debug("JPC %s candidate %s: %s", mode, candidate.get("url"), reason)

    wanted_artist, candidate_artist = wanted.get("artist"), candidate.get("artist")
    if not artist_matches(wanted_artist, candidate_artist, ignore_artist_genre_suffix):
        report(
            f"rejected: artist mismatch or missing "
            f"(wanted={wanted_artist!r}, candidate={candidate_artist!r})"
        )
        return None
    if normalized(wanted_artist) != normalized(candidate_artist):
        report(
            f"artist matched after ignoring JPC genre suffix: "
            f"{candidate_artist!r} matches {wanted_artist!r}"
        )
    if not normalized(wanted.get("title")) or normalized(wanted["title"]) != normalized(
        candidate.get("title")
    ):
        report("rejected: title mismatch or missing")
        return None
    if mode == "group":
        report("eligible: artist and title match")
        return 0
    if wanted.get("barcode") and candidate.get("barcode") != wanted["barcode"]:
        report("rejected: barcode conflict")
        return None
    if (
        wanted.get("format")
        and candidate.get("format")
        and wanted["format"] != candidate["format"]
    ):
        report("rejected: media format conflict")
        return None
    comparisons = {}
    for key in ("format", "discs", "track_count", "year", "label", "catno"):
        a, b = wanted.get(key), candidate.get(key)
        if a and b:
            comparisons[key] = normalized(a) == normalized(b)
    if wanted.get("tracks") and candidate.get("tracks"):
        comparisons["tracks"] = [normalized(t) for t in wanted["tracks"]] == [
            normalized(t) for t in candidate["tracks"]
        ]
    if mode == "strict":
        if wanted.get("format") == "mixed" or candidate.get("format") == "mixed":
            report("rejected: mixed media format")
            return None
        conflicts = [key for key, same in comparisons.items() if not same]
        if conflicts:
            report("rejected: edition conflicts: " + ", ".join(conflicts))
            return None
        if not comparisons.get("format"):
            report("rejected: missing matching media format")
            return None
        # Exact track sequence plus a further edition signal, or catalogue number.
        if not (
            comparisons.get("catno")
            or (
                comparisons.get("tracks")
                and any(comparisons.get(k) for k in ("year", "label"))
            )
        ):
            report("rejected: insufficient edition evidence")
            return None
    score = sum(
        weight if comparisons.get(k) else -weight if k in comparisons else 0
        for k, weight in (
            ("format", 4),
            ("discs", 3),
            ("tracks", 6),
            ("track_count", 2),
            ("year", 2),
            ("label", 2),
            ("catno", 6),
        )
    )
    evidence = ", ".join(
        f"{key}={'match' if same else 'conflict'}" for key, same in comparisons.items()
    )
    report(f"eligible: score={score}; {evidence or 'no comparable edition fields'}")
    return score


def choose_candidate(
    wanted, candidates, mode, debug=None, *, ignore_artist_genre_suffix=False
):
    scored = []
    for candidate in candidates:
        score = match_score(
            wanted,
            candidate,
            mode,
            debug=debug,
            ignore_artist_genre_suffix=ignore_artist_genre_suffix,
        )
        if score is not None:
            scored.append((score, candidate))
    if not scored:
        return None
    best = max(score for score, _ in scored)
    winners = {c["barcode"]: c for score, c in scored if score == best}
    if mode != "group" and len(winners) != 1:
        if debug:
            debug(
                "JPC %s matching ambiguous: %s distinct barcodes at score %s",
                mode,
                len(winners),
                best,
            )
        return None
    return next(iter(winners.values()))
