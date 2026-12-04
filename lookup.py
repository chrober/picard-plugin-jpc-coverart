"""Conservative JPC product parsing and edition matching (no network I/O)."""
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import quote_plus, urljoin, urlsplit

from .barcode import normalize_barcode

BASE = "https://www.jpc.de"
MAX_PRODUCTS = 6
DEFAULTS = {"barcode_lookup": True, "url_lookup": True, "search_lookup": True,
            "matching": "strict", "square_only": False}
MODES = ("strict", "relaxed", "group")


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", str(value or "")).casefold()))


def many(value):
    return value if isinstance(value, list) else [value] if value is not None else []


def product_url(value):
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(urljoin(BASE, value))
    except ValueError:
        return None
    if (parts.scheme not in ("http", "https") or parts.netloc.lower() not in ("jpc.de", "www.jpc.de")
            or not re.search(r"/hnum/\d+/?$", parts.path)):
        return None
    return BASE + parts.path.rstrip("/")


def relationship_urls(release):
    return list(dict.fromkeys(url for rel in (release or {}).get("relations", [])
        if rel.get("target-type") == "url"
        if (url := product_url((rel.get("url") or {}).get("resource")))))[:MAX_PRODUCTS]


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


def search_results(html):
    return Page(html).links[:MAX_PRODUCTS]


def field(text, label):
    match = re.search(r"(?:^|\n)" + re.escape(label) + r"\s*:\s*([^\n]+)", text, re.I)
    return match.group(1).strip() if match else ""


def format_key(value):
    value = normalized(value)
    if "digital" in value or "download" in value:
        return "digital"
    if "sacd" in value:
        return "sacd"
    if "blu ray" in value:
        return "bluray"
    if "dvd" in value:
        return "dvd"
    if "vinyl" in value or re.search(r"\blps?\b", value):
        return "vinyl"
    if re.search(r"\bcds?\b", value):
        return "cd"
    if "cassette" in value:
        return "cassette"
    return ""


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
            if not isinstance(album, dict) or "MusicAlbum" not in many(album.get("@type")):
                continue
            artists = [a["name"] for a in many(album.get("byArtist"))
                       if isinstance(a, dict) and isinstance(a.get("name"), str) and a["name"].strip()]
            raw_tracks = many(album.get("track"))
            tracks = [t["name"] for t in raw_tracks
                      if isinstance(t, dict) and isinstance(t.get("name"), str) and t["name"].strip()]
            if len(tracks) != len(raw_tracks):
                tracks = []
            text = "\n".join(page.text)
            category = str(node.get("category") or "")
            disc_counts = {int(n) for n in re.findall(r"(?:Disk|Disc)\s+\d+\s+von\s+(\d+)", text, re.I)}
            count = next(iter(disc_counts)) if len(disc_counts) == 1 else None
            # A bare category (e.g. CD) does not establish a medium count.
            if count is None:
                explicit_count = re.fullmatch(r"(\d+)\s+(?:CDs?|LPs?|DVDs?|SACDs?|Blu-rays?)", category, re.I)
                if explicit_count:
                    count = int(explicit_count[1])
            date = field(text, "Erscheinungstermin")
            year = re.search(r"\b(\d{4})\b", date)
            # datePublished in JPC JSON-LD can be a page timestamp. Use explicit release date only.
            barcode = normalize_barcode(node.get("gtin") or node.get("gtin13") or node.get("gtin12"))
            image = node.get("image") or album.get("image")
            # Only accept a known JPC front-cover URL for the selected product.
            match = re.fullmatch(r"https://media1\.jpc\.de/image/w\d+/front/0/(\d{12,13})\.jpg", image or "") if isinstance(image, str) else None
            image_code = normalize_barcode(match[1]) if match else None
            if not image_code or (barcode and barcode != image_code):
                return None
            return dict(url=url, title=album.get("name") or node.get("name"),
                        artist=" & ".join(artists), barcode=barcode or image_code,
                        format=format_key(category), discs=count, tracks=tracks,
                        track_count=album.get("numTracks") or len(tracks) or None, year=year[0] if year else "",
                        label=field(text, "Label"), catno=field(text, "Katalognummer"))
    return None


def release_facts(metadata, release):
    release = release or {}
    media = release.get("media") or []
    formats = {format_key(m.get("format")) for m in media}
    tracks = [t.get("title") or (t.get("recording") or {}).get("title") or ""
              for m in media for t in m.get("tracks", [])]
    labels = release.get("label-info") or []
    label = ((labels[0].get("label") or {}).get("name") if labels else "") or metadata.get("label")
    catno = (labels[0].get("catalog-number") if labels else "") or metadata.get("catalognumber")
    return dict(artist=metadata.get("albumartist"), title=metadata.get("album"),
                barcode=normalize_barcode(metadata.get("barcode")),
                format=next(iter(formats)) if len(formats) == 1 else format_key(metadata.get("media")) if not media else "",
                discs=len(media) or None, tracks=tracks, track_count=len(tracks) or None,
                year=str(release.get("date") or metadata.get("date") or "")[:4],
                label=label, catno=catno)


def match_score(wanted, candidate, mode):
    if not all(normalized(wanted.get(k)) and normalized(wanted[k]) == normalized(candidate.get(k))
               for k in ("artist", "title")):
        return None
    if mode == "group":
        return 0
    if wanted.get("barcode") and candidate.get("barcode") != wanted["barcode"]:
        return None
    if wanted.get("format") and candidate.get("format") and wanted["format"] != candidate["format"]:
        return None
    comparisons = {}
    for key in ("format", "discs", "track_count", "year", "label", "catno"):
        a, b = wanted.get(key), candidate.get(key)
        if a and b:
            comparisons[key] = normalized(a) == normalized(b)
    if wanted.get("tracks") and candidate.get("tracks"):
        comparisons["tracks"] = ([normalized(t) for t in wanted["tracks"]] ==
                                 [normalized(t) for t in candidate["tracks"]])
    if mode == "strict":
        if not comparisons.get("format") or False in comparisons.values():
            return None
        # Exact track sequence plus a further edition signal, or catalogue number.
        if not (comparisons.get("catno") or
                (comparisons.get("tracks") and any(comparisons.get(k) for k in ("year", "label")))):
            return None
    return sum(weight if comparisons.get(k) else -weight if k in comparisons else 0
               for k, weight in (("format", 4), ("discs", 3), ("tracks", 6),
                                 ("track_count", 2), ("year", 2), ("label", 2), ("catno", 6)))


def choose_candidate(wanted, candidates, mode):
    scored = [(score, candidate) for candidate in candidates
              if (score := match_score(wanted, candidate, mode)) is not None]
    if not scored:
        return None
    best = max(score for score, _ in scored)
    winners = {c["barcode"]: c for score, c in scored if score == best}
    if mode != "group" and len(winners) != 1:
        return None
    return next(iter(winners.values()))
