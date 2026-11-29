#!/usr/bin/env python3
"""Normalize, validate, and render the site's JSON content.

The pipeline deliberately uses only Python's standard library so that content
updates work in a fresh checkout without OpenCV, NumPy, or network access.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import struct
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PUBLICATIONS_DIR = ROOT / "pubs"
TALKS_DIR = ROOT / "talks"
SOFTWARE_DIR = ROOT / "software"
ARCHIVAL_MEDIA_EXTENSIONS = {".key", ".m4v", ".mov", ".mp3", ".mp4", ".pptx"}

MONTHS = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}

PUBLICATION_TYPES = {
    "abstract",
    "book",
    "book_chapter",
    "booklet",
    "conference",
    "course_notes",
    "editorial",
    "journal",
    "poster",
    "proceedings",
    "state_of_the_art",
    "technical_report",
    "thesis",
}

TYPE_ALIASES = {
    "abstract": "abstract",
    "book": "book",
    "booklet": "booklet",
    "chapter": "book_chapter",
    "conference": "conference",
    "course notes": "course_notes",
    "editorial": "editorial",
    "journal": "journal",
    "poster": "poster",
    "proceedings": "proceedings",
    "star paper": "state_of_the_art",
    "techreport": "technical_report",
    "thesis": "thesis",
}

TYPE_LABELS = {
    "abstract": "Abstract",
    "book": "Book",
    "book_chapter": "Book chapter",
    "booklet": "Booklet",
    "conference": "Conference",
    "course_notes": "Course notes",
    "editorial": "Editorial",
    "journal": "Journal",
    "poster": "Poster",
    "proceedings": "Proceedings",
    "state_of_the_art": "State of the art",
    "technical_report": "Technical report",
    "thesis": "Thesis",
}

ACTIVITY_TYPE_LABELS = {
    "talk": "Talks & presentations",
    "outreach": "Media & outreach",
    "funding": "Funding & venture",
    "service": "Professional service",
    "teaching": "Teaching",
}

LINK_ALIASES = {
    "abstract-link": "abstract",
    "arxiv-link": "arxiv",
    "book-link": "book",
    "code-link": "code",
    "conference-link": "venue",
    "data-link": "data",
    "doi-link": "doi",
    "image-link": "image",
    "linkedin-link": "linkedin",
    "paper-link": "paper",
    "poster-link": "poster",
    "publisher-link": "publisher",
    "research-gate-link": "researchgate",
    "researchgate-link": "researchgate",
    "slides-link": "slides",
    "supp-link": "supplementary",
    "talk-link": "talk",
    "talk-video": "talk",
    "teaser-link": "teaser",
    "thesis-link": "thesis",
    "twitter-link": "twitter",
    "venue-link": "venue",
    "video-link": "video",
    "web-link": "website",
}

LINK_LABELS = {
    "abstract": "Abstract",
    "materials": "Open materials",
    "course": "Current course",
    "archive": "Archived listing",
    "arxiv": "arXiv",
    "book": "Book",
    "code": "Code",
    "data": "Data",
    "doi": "DOI",
    "image": "Image",
    "linkedin": "LinkedIn",
    "paper": "Paper",
    "poster": "Poster",
    "publisher": "Publisher",
    "researchgate": "ResearchGate",
    "source": "Source",
    "slides": "Slides",
    "supplementary": "Supplementary",
    "talk": "Talk",
    "teaser": "Teaser",
    "thesis": "Thesis",
    "twitter": "Twitter",
    "venue": "Venue",
    "video": "Video",
    "website": "Website",
}

LINK_ORDER = {key: index for index, key in enumerate(LINK_LABELS)}


class ContentError(ValueError):
    """Raised when a content record does not match the canonical model."""


def clean_string(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ContentError(f"{field} must be a string")
    return value.strip()


def parse_bool(value: Any, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    raise ContentError(f"{field} must be a boolean")


def parse_year(value: Any) -> int:
    if isinstance(value, bool):
        raise ContentError("year must be an integer")
    try:
        year = int(value)
    except (TypeError, ValueError) as error:
        raise ContentError("year must be an integer") from error
    if not 1900 <= year <= 2100:
        raise ContentError("year must be between 1900 and 2100")
    return year


def parse_day(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ContentError(f"{field} must be an integer")
    try:
        day = int(value)
    except (TypeError, ValueError) as error:
        raise ContentError(f"{field} must be an integer") from error
    if not 1 <= day <= 31:
        raise ContentError(f"{field} must be between 1 and 31")
    return day


def link_values(value: Any, field: str) -> list[str]:
    values = value if isinstance(value, list) else [value]
    result: list[str] = []
    for item in values:
        text = clean_string(item, field)
        if text and text not in result:
            result.append(text)
    return result


def merge_link(links: dict[str, list[str]], kind: str, value: Any, field: str) -> None:
    for link in link_values(value, field):
        links.setdefault(kind, [])
        if link not in links[kind]:
            links[kind].append(link)


def normalize_links(raw: dict[str, Any]) -> dict[str, list[str]]:
    links: dict[str, list[str]] = {}
    canonical = raw.get("links", {})
    if canonical:
        if not isinstance(canonical, dict):
            raise ContentError("links must be an object")
        for kind, value in canonical.items():
            merge_link(links, clean_string(kind, "link type"), value, f"links.{kind}")
    for legacy_key, kind in LINK_ALIASES.items():
        if legacy_key in raw:
            merge_link(links, kind, raw[legacy_key], legacy_key)
    return dict(sorted(links.items(), key=lambda item: (LINK_ORDER.get(item[0], 999), item[0])))


def ensure_known_keys(raw: dict[str, Any], allowed: set[str], source: Path) -> None:
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ContentError(f"{source}: unknown fields: {', '.join(unknown)}")


def normalize_publication(raw: dict[str, Any], source: Path) -> dict[str, Any]:
    allowed = {
        "title",
        "authors",
        "venue",
        "year",
        "month",
        "corresponding",
        "reviewed",
        "type",
        "abstract",
        "prize",
        "icon",
        "icon-link",
        "links",
        "note",
        "Note",
        "BFI",
        *LINK_ALIASES.keys(),
    }
    ensure_known_keys(raw, allowed, source)

    authors = raw.get("authors")
    if isinstance(authors, str):
        authors = [authors]
    if not isinstance(authors, list) or not authors:
        raise ContentError(f"{source}: authors must be a non-empty array")

    raw_type = clean_string(raw.get("type"), "type")
    publication_type = TYPE_ALIASES.get(raw_type.lower(), raw_type)
    if publication_type not in PUBLICATION_TYPES:
        raise ContentError(f"{source}: unknown publication type: {raw_type}")

    icon = clean_string(raw.get("icon", raw.get("icon-link")), "icon")
    record: dict[str, Any] = {
        "title": clean_string(raw.get("title"), "title"),
        "authors": [clean_string(author, "author") for author in authors],
        "venue": clean_string(raw.get("venue"), "venue"),
        "year": parse_year(raw.get("year")),
        "corresponding": parse_bool(raw.get("corresponding"), "corresponding"),
        "reviewed": parse_bool(raw.get("reviewed"), "reviewed"),
        "type": publication_type,
        "icon": icon,
    }
    for field in ("month", "abstract", "prize"):
        if field in raw:
            value = clean_string(raw[field], field)
            if value:
                record[field] = value
    note_value = raw.get("note", raw.get("Note"))
    if note_value is not None:
        note = clean_string(note_value, "note")
        if note:
            record["note"] = note
    links = normalize_links(raw)
    if links:
        record["links"] = links
    return record


def normalize_talk(raw: dict[str, Any], source: Path) -> dict[str, Any]:
    allowed = {"title", "venue", "year", "month", "type", "day", "end_day", "links", *LINK_ALIASES.keys()}
    ensure_known_keys(raw, allowed, source)
    activity_type = clean_string(raw.get("type"), "type")
    if activity_type not in ACTIVITY_TYPE_LABELS:
        raise ContentError(f"{source}: unknown activity type: {activity_type}")
    record: dict[str, Any] = {
        "title": clean_string(raw.get("title"), "title"),
        "venue": clean_string(raw.get("venue"), "venue"),
        "year": parse_year(raw.get("year")),
        "type": activity_type,
    }
    if "month" in raw:
        month = clean_string(raw["month"], "month")
        if month:
            record["month"] = month
    for field in ("day", "end_day"):
        if field in raw:
            record[field] = parse_day(raw[field], field)
    links = normalize_links(raw)
    if links:
        record["links"] = links
    return record


def normalize_software(raw: dict[str, Any], source: Path) -> dict[str, Any]:
    allowed = {"title", "description", "links", *LINK_ALIASES.keys()}
    ensure_known_keys(raw, allowed, source)
    record: dict[str, Any] = {"title": clean_string(raw.get("title"), "title")}
    if raw.get("description"):
        record["description"] = clean_string(raw["description"], "description")
    links = normalize_links(raw)
    if links:
        record["links"] = links
    return record


def json_files(directory: Path) -> list[Path]:
    return sorted(directory.rglob("*.json"))


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ContentError(f"{path}:{error.lineno}:{error.colno}: {error.msg}") from error
    if not isinstance(value, dict):
        raise ContentError(f"{path}: top-level JSON value must be an object")
    return value


def normalize_all(write: bool) -> tuple[list[tuple[Path, dict[str, Any]]], ...]:
    groups: list[list[tuple[Path, dict[str, Any]]]] = []
    for directory, normalizer in (
        (PUBLICATIONS_DIR, normalize_publication),
        (TALKS_DIR, normalize_talk),
        (SOFTWARE_DIR, normalize_software),
    ):
        records: list[tuple[Path, dict[str, Any]]] = []
        for path in json_files(directory):
            record = normalizer(load_json(path), path)
            records.append((path, record))
            if write:
                serialized = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
                if path.read_text(encoding="utf-8") != serialized:
                    path.write_text(serialized, encoding="utf-8")
        groups.append(records)
    return tuple(groups)  # type: ignore[return-value]


def png_dimensions(path: Path) -> tuple[int, int]:
    try:
        header = path.read_bytes()[:24]
    except OSError as error:
        raise ContentError(f"missing image: {path}") from error
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ContentError(f"{path}: icon must be a valid PNG")
    return struct.unpack(">II", header[16:24])


def validate_link(link: str, source: Path) -> None:
    parsed = urlparse(link)
    if parsed.scheme:
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ContentError(f"{source}: invalid URL: {link}")
        return
    target = (source.parent / link).resolve()
    if ROOT not in target.parents:
        raise ContentError(f"{source}: local link escapes the site root: {link}")
    if not target.is_file():
        raise ContentError(f"{source}: local link does not exist: {link}")


def validate_record(record: dict[str, Any], source: Path, kind: str) -> None:
    if not record["title"]:
        raise ContentError(f"{source}: title cannot be empty")
    if kind in {"publication", "talk"}:
        if not record["venue"]:
            raise ContentError(f"{source}: venue cannot be empty")
        if "month" in record and record["month"] not in MONTHS:
            raise ContentError(f"{source}: invalid month: {record['month']}")
    if kind == "talk":
        if record["type"] not in ACTIVITY_TYPE_LABELS:
            raise ContentError(f"{source}: invalid activity type: {record['type']}")
        day = record.get("day")
        end_day = record.get("end_day")
        if day is not None and "month" not in record:
            raise ContentError(f"{source}: day requires month")
        if end_day is not None and day is None:
            raise ContentError(f"{source}: end_day requires day")
        for field, value in (("day", day), ("end_day", end_day)):
            if value is not None:
                try:
                    date(record["year"], MONTHS[record["month"]], value)
                except ValueError as error:
                    raise ContentError(f"{source}: invalid {field}: {value}") from error
        if day is not None and end_day is not None and end_day < day:
            raise ContentError(f"{source}: end_day cannot be earlier than day")
    if kind == "publication":
        if not all(record["authors"]):
            raise ContentError(f"{source}: authors cannot contain empty names")
        icon = (source.parent / record["icon"]).resolve()
        width, height = png_dimensions(icon)
        if width <= 0 or height <= 0:
            raise ContentError(f"{source}: icon dimensions must be positive")
    for values in record.get("links", {}).values():
        if not isinstance(values, list) or not values:
            raise ContentError(f"{source}: link values must be non-empty arrays")
        for link in values:
            validate_link(link, source)


def validate_all(groups: tuple[list[tuple[Path, dict[str, Any]]], ...]) -> list[str]:
    warnings: list[str] = []
    publications, talks, software = groups
    for kind, records in (("publication", publications), ("talk", talks), ("software", software)):
        for source, record in records:
            validate_record(record, source, kind)

    referenced_local_assets: set[Path] = set()
    for records in groups:
        for source, record in records:
            for values in record.get("links", {}).values():
                for link in values:
                    if not urlparse(link).scheme:
                        referenced_local_assets.add((source.parent / link).resolve())

    for directory in (PUBLICATIONS_DIR, TALKS_DIR):
        for path in directory.rglob("*"):
            if path.is_file() and path.suffix.lower() in ARCHIVAL_MEDIA_EXTENSIONS and path.resolve() not in referenced_local_assets:
                raise ContentError(
                    f"{path}: unreferenced archival media belongs in the private erleben-media-archive repository"
                )

    titles: dict[str, list[Path]] = defaultdict(list)
    for source, record in publications:
        titles[record["title"].casefold()].append(source)
    for paths in titles.values():
        if len(paths) > 1:
            warnings.append("duplicate publication title: " + ", ".join(str(p.relative_to(ROOT)) for p in paths))
    return warnings


def e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def without_period(value: str) -> str:
    return value[:-1] if value.endswith(".") else value


def asset_url(source: Path, link: str) -> str:
    if urlparse(link).scheme:
        return link
    return "/" + (source.parent / link).resolve().relative_to(ROOT).as_posix()


def joined_authors(authors: list[str]) -> str:
    styled = [f'<strong class="publication-self">{e(name)}</strong>' if "Kenny Erleben" in name else e(name) for name in authors]
    if len(styled) == 1:
        return styled[0]
    if len(styled) == 2:
        return f"{styled[0]} and {styled[1]}"
    return ", ".join(styled[:-1]) + f", and {styled[-1]}"


def render_links(source: Path, links: dict[str, list[str]]) -> str:
    items: list[str] = []
    for kind, values in sorted(links.items(), key=lambda item: (LINK_ORDER.get(item[0], 999), item[0])):
        label = LINK_LABELS.get(kind, kind.replace("_", " ").title())
        for index, link in enumerate(values, start=1):
            suffix = f" {index}" if len(values) > 1 else ""
            items.append(f'<a class="resource-link" href="{e(asset_url(source, link))}">{e(label + suffix)}</a>')
    return "\n".join(items)


def front_matter(title: str, permalink: str, description: str) -> str:
    return f"---\nlayout: default\ntitle: {title}\npermalink: {permalink}\ndescription: {description}\n---\n"


def render_publications(records: list[tuple[Path, dict[str, Any]]]) -> str:
    ordered = sorted(
        records,
        key=lambda item: (-item[1]["year"], -MONTHS.get(item[1].get("month", ""), 0), item[1]["title"].casefold()),
    )
    years = sorted({record["year"] for _, record in ordered}, reverse=True)
    peer_reviewed = sum(record["reviewed"] for _, record in ordered)
    start_year = min(years)
    output = [front_matter("Publications", "/publications/", "Research publications by Kenny Erleben.")]
    output.append(f"""
<header class="page-hero page-hero--publications">
  <p class="eyebrow">Research archive</p>
  <h1>Publications</h1>
  <p class="page-intro">Work spanning computer graphics, physical simulation, numerical methods, and virtual human twins.</p>
  <div class="stat-row" aria-label="Publication summary">
    <div><strong>{len(ordered)}</strong><span>works</span></div>
    <div><strong>{peer_reviewed}</strong><span>peer reviewed</span></div>
    <div><strong>{start_year}–{max(years)}</strong><span>publication years</span></div>
  </div>
  <p class="subpage-link"><a href="/bibliometrics/">Explore publication statistics <span aria-hidden="true">→</span></a></p>
</header>
<section class="publication-tools" aria-label="Filter publications">
  <label class="search-field"><span>Search</span><input id="publication-search" type="search" placeholder="Title, author, venue…" autocomplete="off"></label>
  <label class="select-field"><span>Year</span><select id="publication-year"><option value="">All years</option>{"".join(f'<option value="{year}">{year}</option>' for year in years)}</select></label>
  <p id="publication-status" class="filter-status" aria-live="polite">Showing all {len(ordered)} works</p>
</section>
<div class="publication-list" id="publication-list">
""")
    for source, record in ordered:
        title = without_period(record["title"])
        search_text = " ".join([record["title"], *record["authors"], record["venue"], str(record["year"])]).casefold()
        icon_url = "/" + (source.parent / record["icon"]).relative_to(ROOT).as_posix()
        prize = f'<p class="publication-prize">{e(without_period(record["prize"]))}</p>' if record.get("prize") else ""
        abstract = ""
        if record.get("abstract"):
            abstract = f'<details class="publication-abstract"><summary>Read abstract</summary><p>{e(record["abstract"])}</p></details>'
        output.append(f"""
  <article class="publication-card" data-year="{record["year"]}" data-search="{e(search_text)}">
    <img class="publication-image" src="{e(icon_url)}" alt="" loading="lazy" width="128" height="128">
    <div class="publication-content">
      <div class="publication-meta"><span>{record["year"]}</span><span>{e(TYPE_LABELS[record["type"]])}</span>{"<span>Peer reviewed</span>" if record["reviewed"] else ""}</div>
      {prize}
      <h2>{e(title)}</h2>
      <p class="publication-authors">{joined_authors(record["authors"])}</p>
      <p class="publication-venue">{e(without_period(record["venue"]))}</p>
      <div class="resource-links">{render_links(source, record.get("links", {}))}</div>
      {abstract}
    </div>
  </article>
""")
    output.append('</div>\n<p class="empty-state" id="publication-empty" hidden>No publications match those filters.</p>\n')
    return "".join(output)


def author_position_counts(records: list[tuple[Path, dict[str, Any]]]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for _, record in records:
        authors = record["authors"]
        if len(authors) == 1 and "Kenny Erleben" in authors[0]:
            counts["single"] += 1
        elif authors:
            if "Kenny Erleben" in authors[0]:
                counts["first"] += 1
            if "Kenny Erleben" in authors[-1]:
                counts["last"] += 1
    return counts


def render_bibliometrics(records: list[tuple[Path, dict[str, Any]]]) -> str:
    years = Counter(record["year"] for _, record in records)
    first_year, last_year = min(years), max(years)
    complete_years = list(range(first_year, last_year + 1))
    average = sum(years.values()) / len(complete_years)
    variance = sum((years[year] - average) ** 2 for year in complete_years) / len(complete_years)
    positions = author_position_counts(records)
    types = Counter(record["type"] for _, record in records)
    prizes = sum("prize" in record for _, record in records)
    corresponding = sum(record["corresponding"] for _, record in records)
    reviewed = sum(record["reviewed"] for _, record in records)
    max_count = max(years.values())

    output = [front_matter("Bibliometrics", "/bibliometrics/", "Publication statistics and research profiles for Kenny Erleben.")]
    output.append(f"""
<header class="page-hero">
  <p class="subpage-link subpage-link--back"><a href="/publications/"><span aria-hidden="true">←</span> Publications</a></p>
  <p class="eyebrow">Research at a glance</p>
  <h1>Bibliometrics</h1>
  <p class="page-intro">A transparent summary calculated directly from the publication archive.</p>
</header>
<section class="metric-grid" aria-label="Key publication metrics">
  <div class="metric-card"><strong>{len(records)}</strong><span>Total works</span></div>
  <div class="metric-card"><strong>{reviewed}</strong><span>Peer reviewed</span></div>
  <div class="metric-card"><strong>{corresponding}</strong><span>Corresponding author</span></div>
  <div class="metric-card"><strong>{prizes}</strong><span>Prizes</span></div>
</section>
<section class="content-section two-column">
  <div>
    <p class="eyebrow">Authorship</p>
    <h2>Contribution profile</h2>
    <dl class="definition-stats">
      <div><dt>First author</dt><dd>{positions["first"]}</dd></div>
      <div><dt>Last author</dt><dd>{positions["last"]}</dd></div>
      <div><dt>Single author</dt><dd>{positions["single"]}</dd></div>
      <div><dt>Average works per year</dt><dd>{average:.1f}</dd></div>
      <div><dt>Annual standard deviation</dt><dd>{math.sqrt(variance):.1f}</dd></div>
    </dl>
  </div>
  <div>
    <p class="eyebrow">Publication types</p>
    <h2>Archive composition</h2>
    <dl class="definition-stats">
      {"".join(f"<div><dt>{e(TYPE_LABELS[kind])}</dt><dd>{count}</dd></div>" for kind, count in sorted(types.items(), key=lambda item: (-item[1], item[0])))}
    </dl>
  </div>
</section>
<section class="content-section">
  <p class="eyebrow">{first_year}–{last_year}</p>
  <h2>Works by year</h2>
  <div class="year-chart" role="img" aria-label="Bar chart showing publication count by year">
""")
    for year in complete_years:
        count = years[year]
        height = 8 + round((count / max_count) * 92)
        output.append(
            f'<div class="year-bar"><span class="year-value">{count}</span><span class="bar" style="height:{height}%"></span><span class="year-label">{year}</span></div>\n'
        )
    output.append("""  </div>
</section>
<section class="content-section profile-links">
  <p class="eyebrow">External profiles</p>
  <h2>Follow the research</h2>
  <div class="resource-links">
    <a class="resource-link" href="https://scholar.google.com/citations?user=CQkvlpUAAAAJ">Google Scholar</a>
    <a class="resource-link" href="https://www.researchgate.net/profile/Kenny-Erleben/4">ResearchGate</a>
    <a class="resource-link" href="https://orcid.org/0000-0001-6808-4747">ORCID</a>
    <a class="resource-link" href="https://dblp.org/pid/88/4453.html">DBLP</a>
    <a class="resource-link" href="https://www.semanticscholar.org/author/Kenny-Erleben/2253410">Semantic Scholar</a>
  </div>
</section>
""")
    return "".join(output)


def activity_date(record: dict[str, Any]) -> tuple[str, str]:
    year = record["year"]
    month = record.get("month")
    if month is None:
        return str(year), str(year)
    month_number = MONTHS[month]
    day = record.get("day")
    if day is None:
        return f"{year}-{month_number:02d}", f"{month} {year}"
    end_day = record.get("end_day")
    day_label = f"{day}–{end_day}" if end_day is not None else str(day)
    return f"{year}-{month_number:02d}-{day:02d}", f"{day_label} {month} {year}"


def render_talks(records: list[tuple[Path, dict[str, Any]]]) -> str:
    ordered = sorted(
        records,
        key=lambda item: (
            -item[1]["year"],
            -MONTHS.get(item[1].get("month", ""), 0),
            -item[1].get("day", 0),
            item[1]["title"].casefold(),
        ),
    )
    output = [
        front_matter(
            "Activities",
            "/talks/",
            "Selected research leadership, service, teaching, funding, talks, and public engagement by Kenny Erleben.",
        )
    ]
    years = sorted({record["year"] for _, record in ordered}, reverse=True)
    present_types = {record["type"] for _, record in ordered}
    output.append(f"""
<header class="page-hero">
  <p class="eyebrow">Research beyond papers</p>
  <h1>Activities</h1>
  <p class="page-intro">Selected research leadership, professional service, teaching, funding, talks, and public engagement across simulation, digital twins, and medical-device innovation.</p>
  <div class="stat-row" aria-label="Activity summary">
    <div><strong>{len(ordered)}</strong><span>activities</span></div>
    <div><strong>{len(present_types)}</strong><span>activity types</span></div>
    <div><strong>{min(years)}–{max(years)}</strong><span>activity years</span></div>
  </div>
</header>
<section class="publication-tools activity-tools" aria-label="Filter activities">
  <label class="search-field"><span>Search</span><input id="activity-search" type="search" placeholder="Title, topic, organization…" autocomplete="off"></label>
  <label class="select-field"><span>Year</span><select id="activity-year"><option value="">All years</option>{"".join(f'<option value="{year}">{year}</option>' for year in years)}</select></label>
  <label class="select-field"><span>Type</span><select id="activity-type"><option value="">All types</option>{"".join(f'<option value="{kind}">{e(label)}</option>' for kind, label in ACTIVITY_TYPE_LABELS.items() if kind in present_types)}</select></label>
  <p id="activity-status" class="filter-status" aria-live="polite">Showing all {len(ordered)} activities</p>
</section>
<div class="timeline" id="activity-list" aria-label="Activities timeline">
""")
    for source, record in ordered:
        datetime_value, date_label = activity_date(record)
        activity_type = record["type"]
        type_label = ACTIVITY_TYPE_LABELS[activity_type]
        search_text = " ".join([record["title"], record["venue"], type_label, str(record["year"])]).casefold()
        output.append(f"""
  <article class="timeline-item activity-card" data-year="{record['year']}" data-type="{e(activity_type)}" data-search="{e(search_text)}">
    <time datetime="{datetime_value}">{e(date_label)}</time>
    <div>
      <span class="activity-type">{e(type_label)}</span>
      <h2>{e(without_period(record["title"]))}</h2>
      <p>{e(without_period(record["venue"]))}</p>
      <div class="resource-links">{render_links(source, record.get("links", {}))}</div>
    </div>
  </article>
""")
    output.append('</div>\n<p class="empty-state" id="activity-empty" hidden>No activities match those filters.</p>\n')
    return "".join(output)


def render_software(records: list[tuple[Path, dict[str, Any]]]) -> str:
    ordered = sorted(records, key=lambda item: item[1]["title"].casefold())
    output = [front_matter("Software", "/software/", "Open-source software projects by Kenny Erleben and collaborators.")]
    output.append("""
<header class="page-hero">
  <p class="eyebrow">Open source</p>
  <h1>Software</h1>
  <p class="page-intro">Research code and experimental tools for simulation, numerical methods, and geometry processing.</p>
</header>
<div class="software-grid">
""")
    for source, record in ordered:
        description = f"<p>{e(record['description'])}</p>" if record.get("description") else ""
        links = record.get("links", {})
        resources = (
            f'<div class="resource-links">{render_links(source, links)}</div>' if links else ""
        )
        output.append(f"""
  <article class="software-card">
    <div class="software-mark" aria-hidden="true">&lt;/&gt;</div>
    <h2>{e(without_period(record["title"]))}</h2>
    {description}
    {resources}
  </article>
""")
    output.append("</div>\n")
    return "".join(output)


def clean_output(value: str) -> str:
    """Return deterministic generated text without trailing whitespace."""
    return "\n".join(line.rstrip() for line in value.splitlines()) + "\n"


def rendered_pages(groups: tuple[list[tuple[Path, dict[str, Any]]], ...]) -> dict[Path, str]:
    publications, talks, software = groups
    return {
        ROOT / "publications.html": clean_output(render_publications(publications)),
        ROOT / "bibliometrics.html": clean_output(render_bibliometrics(publications)),
        ROOT / "talks.html": clean_output(render_talks(talks)),
        ROOT / "software.html": clean_output(render_software(software)),
    }


def write_pages(pages: dict[Path, str]) -> int:
    changed = 0
    for path, content in pages.items():
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current != content:
            path.write_text(content, encoding="utf-8")
            changed += 1
            print(f"generated {path.relative_to(ROOT)}")
    return changed


def check_pages(pages: dict[Path, str]) -> None:
    stale = [path.relative_to(ROOT) for path, content in pages.items() if not path.exists() or path.read_text(encoding="utf-8") != content]
    if stale:
        raise ContentError("generated pages are stale: " + ", ".join(map(str, stale)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("normalize", "generate", "check"))
    args = parser.parse_args()
    try:
        groups = normalize_all(write=args.command == "normalize")
        warnings = validate_all(groups)
        if args.command == "normalize":
            groups = normalize_all(write=False)
        pages = rendered_pages(groups)
        if args.command in {"normalize", "generate"}:
            write_pages(pages)
        else:
            check_pages(pages)
        publications, talks, software = groups
        print(f"validated {len(publications)} publications, {len(talks)} activities, and {len(software)} software projects")
        for warning in warnings:
            print(f"warning: {warning}")
        return 0
    except ContentError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
