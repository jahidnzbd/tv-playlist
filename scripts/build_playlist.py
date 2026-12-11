#!/usr/bin/env python3
"""Merge public IPTV indexes into one grouped playlist, dropping dead channels.

Reads   : iptv/sources.json
Writes  : iptv/all.m3u, iptv/<group>.m3u, iptv/channels.json
          and the link table between the markers in README.md

Usage:
    python scripts/build_playlist.py                # full run with liveness check
    python scripts/build_playlist.py --no-check     # skip testing (fast, offline)
    python scripts/build_playlist.py --workers 48 --timeout 8
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "iptv" / "sources.json"
OUT_DIR = ROOT / "iptv"
README_PATH = ROOT / "README.md"

BEGIN_PLAYLIST = "<!-- BEGIN:PLAYLIST (auto-generated) -->"
END_PLAYLIST = "<!-- END:PLAYLIST -->"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Group order shown in the playlist and the README.
GROUPS = [
    ("sports", "⚽ Sports"),
    ("ayna", "🟣 Ayna"),
    ("bangla", "🇧🇩 Bangla"),
    ("hindi", "🇮🇳 Hindi"),
    ("english", "🌍 English"),
    ("news", "📰 News"),
    ("movies", "🎬 Movies"),
    ("kids", "🧸 Kids"),
    ("music", "🎵 Music"),
    ("religious", "🕌 Religious"),
    ("other", "📦 Other"),
]

SPORT_WORDS = (
    "sport", "cricket", "football", "soccer", "tennis", "nba", "nfl", "nhl", "mlb", "f1",
    "motogp", "wwe", "golf", "hockey", "kabaddi", "olympic", "racing", "ufc", "boxing",
    "premier league", "isl", "psl", "bpl",
)
KIDS_WORDS = ("kid", "cartoon", "baby", "toon", "junior", "disney", "nick", "pogo", "chutti")
MUSIC_WORDS = ("music", "song", "mtv", "vh1", "9xm", "masti", "beat", "radio", "hits")
MOVIE_WORDS = ("movie", "cinema", "film", "max", "hbo", "star movies", "sony pix", "goldmines")
RELIG_WORDS = ("islam", "quran", "madani", "deen", "sunnah", "bhakti", "aastha", "sanskar", "god", "church", "peace tv")
NEWS_WORDS = ("news", "khobor", "samay", "somoy", "zeenews", "times now", "republic", "abp", "aaj tak")

ATTR_RE = re.compile(r'([a-zA-Z0-9-]+)="([^"]*)"')


def http_get(url: str, timeout: int = 30, tries: int = 3) -> bytes:
    last = ""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - network errors vary wildly
            last = str(exc)
            if attempt == tries - 1:
                break
    raise RuntimeError(last)


# --------------------------------------------------------------------------- #
# Parse
# --------------------------------------------------------------------------- #
def clean(value: str) -> str:
    return " ".join((value or "").split()).strip()


def parse_m3u(text: str, source: dict) -> list[dict]:
    channels: list[dict] = []
    pending: dict | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue

        if line.upper().startswith("#EXTINF"):
            attrs = dict(ATTR_RE.findall(line))
            # Strip every key="value" first: http-user-agent values contain commas
            # ("(KHTML, like Gecko)"), which would otherwise corrupt the title.
            stripped = ATTR_RE.sub("", line)
            title = clean(stripped.split(",", 1)[1]) if "," in stripped else ""
            tvg_id = clean(attrs.get("tvg-id", ""))
            # iptv-org encodes the country in the id: "AnandaTV.bd@SD" -> bd
            match = re.search(r"\.([a-zA-Z]{2})@", tvg_id)
            country = clean(attrs.get("tvg-country", "")).lower()
            if not country and match:
                country = match.group(1).lower()
            if not country:
                country = (source.get("country") or "").lower()

            pending = {
                "name": title or clean(attrs.get("tvg-name", "")),
                "tvg_id": tvg_id,
                "logo": clean(attrs.get("tvg-logo", "")),
                "language": clean(attrs.get("tvg-language", "")) or (source.get("language") or ""),
                "country": country,
                "group": clean(attrs.get("group-title", "")),
                "user_agent": clean(attrs.get("http-user-agent", "")),
                "referrer": clean(attrs.get("http-referrer", "")),
                "source": source["name"],
                "source_genre": source.get("genre", ""),
            }
            continue

        if line.startswith("#"):
            continue

        if pending is not None:
            url = line.split("|", 1)[0].strip()
            if url.lower().startswith(("http://", "https://")):
                pending["url"] = url
                channels.append(pending)
            pending = None

    return channels


# --------------------------------------------------------------------------- #
# Classify
# --------------------------------------------------------------------------- #
def has_any(haystack: str, words: tuple[str, ...]) -> bool:
    return any(word in haystack for word in words)


ENGLISH_COUNTRIES = {"us", "gb", "uk", "au", "ca", "nz", "ie"}

# Platform groups: a channel served from one of these hosts gets its own bucket.
# Only hosts that publish openly accessible HLS are listed. Toffee and Tapmad are
# absent on purpose: they serve DRM/account-token streams only, which this repo
# does not touch. If a public Toffee feed ever appears, add ("toffee", "🍊 Toffee")
# to GROUPS and its domain here - nothing else needs to change.
PROVIDERS = {
    "ayna": ("aynaott", "aynascope"),
}


def genre_of(channel: dict) -> str:
    name = f"{channel.get('name', '')} {channel.get('group', '')}".lower()
    genre = (channel.get("source_genre") or "").lower()

    if genre == "sports" or has_any(name, SPORT_WORDS):
        return "sports"
    if has_any(name, KIDS_WORDS):
        return "kids"
    if has_any(name, RELIG_WORDS):
        return "religious"
    if has_any(name, MUSIC_WORDS):
        return "music"
    if has_any(name, MOVIE_WORDS):
        return "movies"
    if has_any(name, NEWS_WORDS) or genre == "news":
        return "news"
    if genre in {"movies", "music", "kids"}:
        return genre
    return ""


def classify(channel: dict) -> str:
    """Sports first, then language buckets, then genre, then everything else."""
    country = (channel.get("country") or "").lower()
    language = (channel.get("language") or "").lower()

    url = (channel.get("url") or "").lower()
    for key, domains in PROVIDERS.items():
        if any(domain in url for domain in domains):
            return key

    genre = genre_of(channel)
    if genre == "sports":
        return "sports"

    if "bengali" in language or "bangla" in language or country == "bd":
        return "bangla"
    if "hindi" in language or country == "in":
        return "hindi"
    if "english" in language or country in ENGLISH_COUNTRIES:
        return "english"

    return genre or "other"


# --------------------------------------------------------------------------- #
# Liveness
# --------------------------------------------------------------------------- #
def is_alive(channel: dict, timeout: int) -> tuple[dict, bool, str]:
    url = channel["url"]
    headers = {
        "User-Agent": channel.get("user_agent") or UA,
        "Accept": "*/*",
        "Range": "bytes=0-2047",
    }
    if channel.get("referrer"):
        headers["Referer"] = channel["referrer"]
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            content_type = (response.headers.get("Content-Type") or "").lower()
            body = response.read(2048).decode("utf-8", "replace").lstrip()

        if status not in (200, 206):
            return channel, False, f"http-{status}"
        if "mpegurl" in content_type or "#EXTM3U" in body.upper() or "#EXT-X-" in body.upper():
            return channel, True, "ok"
        if "html" in content_type or body[:15].lower().startswith("<!doctype"):
            return channel, False, "html-page"
        return channel, False, "not-a-stream"
    except urllib.error.HTTPError as exc:
        return channel, False, f"http-{exc.code}"
    except Exception as exc:  # noqa: BLE001
        reason = type(exc).__name__.lower()
        if "timed out" in str(exc).lower() or "timeout" in reason:
            return channel, False, "timeout"
        return channel, False, reason


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def m3u_header(title: str) -> list[str]:
    return [
        "#EXTM3U",
        f"# {title}",
        f"# built {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "# source: public free-to-air streams listed by the iptv-org project",
        "# paid, DRM-protected and account-token streams are not included",
        "",
    ]


LABELS = dict(GROUPS)
ORDER = {key: index for index, (key, _) in enumerate(GROUPS)}


def write_m3u(path: Path, channels: list[dict], title: str, group_label: str | None = None) -> None:
    """group_label=None keeps each channel's own group, so one file still groups inside a player."""
    lines = m3u_header(title)
    for channel in sorted(
        channels, key=lambda item: (ORDER.get(item.get("group_key", ""), 99), item["name"].lower())
    ):
        attrs = []
        if channel.get("tvg_id"):
            attrs.append(f'tvg-id="{channel["tvg_id"]}"')
        if channel.get("logo"):
            attrs.append(f'tvg-logo="{channel["logo"]}"')
        if channel.get("language"):
            attrs.append(f'tvg-language="{channel["language"]}"')
        label = group_label or LABELS.get(channel.get("group_key", ""), "Other")
        attrs.append(f'group-title="{label}"')
        lines.append(f"#EXTINF:-1 {' '.join(attrs)},{channel['name']}")
        if channel.get("user_agent"):
            lines.append(f"#EXTVLCOPT:http-user-agent={channel['user_agent']}")
        if channel.get("referrer"):
            lines.append(f"#EXTVLCOPT:http-referrer={channel['referrer']}")
        lines.append(channel["url"])
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def render_readme(meta: dict, groups: dict[str, list[dict]]) -> str:
    lines = [BEGIN_PLAYLIST, "", "## 📡 Grouped playlist (raw links)", ""]
    lines.append(f"**{meta['alive']} working channels** out of {meta['found']} found "
                 f"({meta['found'] - meta['alive']} dead links dropped) · checked "
                 f"{meta['checked_at']} · auto-refreshed every 6 hours.")
    lines.append("")
    lines.append("| Group | Channels | Raw link (paste into any IPTV player) |")
    lines.append("| --- | ---: | --- |")
    lines.append(f"| **Everything** | {meta['alive']} | `iptv/all.m3u` |")
    for key, label in GROUPS:
        count = len(groups.get(key, []))
        if not count:
            continue
        lines.append(f"| {label} | {count} | `iptv/{key}.m3u` |")
    lines.append("")
    lines.append("> On GitHub, the raw form is "
                 "`https://raw.githubusercontent.com/<your-user>/<this-repo>/main/iptv/all.m3u` — "
                 "that is the URL you paste as a playlist/M3U source in VLC, TiviMate, OTT Navigator or IPTV Smarters.")
    lines.append("")
    lines.append(END_PLAYLIST)
    return "\n".join(lines)


def splice_readme(block: str) -> None:
    if not README_PATH.exists():
        README_PATH.write_text("# IPTV\n", encoding="utf-8")
    current = README_PATH.read_text(encoding="utf-8")
    if BEGIN_PLAYLIST in current and END_PLAYLIST in current:
        head, rest = current.split(BEGIN_PLAYLIST, 1)
        tail = rest.split(END_PLAYLIST, 1)[1]
        README_PATH.write_text(head + block + tail, encoding="utf-8", newline="\n")
    else:
        README_PATH.write_text(current.rstrip() + "\n\n" + block + "\n", encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Build a grouped IPTV playlist from public sources.")
    parser.add_argument("--no-check", action="store_true", help="skip the liveness check")
    parser.add_argument(
        "--from-cache",
        action="store_true",
        help="rebuild the .m3u files from iptv/channels.json without re-testing anything",
    )
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--timeout", type=int, default=6)
    parser.add_argument(
        "--min-alive",
        type=float,
        default=25.0,
        help="abort without writing if fewer than this %% of streams answer (default 25). "
             "Guards against a CI runner being geo-blocked from every source at once.",
    )
    args = parser.parse_args()

    config = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    channels: list[dict] = []
    alive: list[dict] = []
    found = 0

    if args.from_cache:
        cached = json.loads((OUT_DIR / "channels.json").read_text(encoding="utf-8"))
        # re-run the classifier so edits to PROVIDERS / keywords apply without re-testing
        alive = [
            dict(channel, group_key=classify({"name": channel["name"], "group": "", "url": channel["url"],
                                              "language": channel.get("language", ""),
                                              "country": channel.get("country", ""),
                                              "source_genre": channel.get("source_genre", "")}))
            for channel in cached["channels"]
        ]
        channels = list(alive)
        found = int(cached.get("found") or len(alive))
        print(f"Rebuilt from iptv/channels.json: {len(alive)} live channels, nothing re-tested.")
    else:
        seen_urls: set[str] = set()
        seen_names: dict[str, int] = {}

        for source in config["sources"]:
            try:
                raw = http_get(source["url"]).decode("utf-8", "replace")
            except RuntimeError as exc:
                print(f"WARNING: source '{source['name']}' failed: {exc}", file=sys.stderr)
                continue
            parsed = parse_m3u(raw, source)
            kept = 0
            for channel in parsed:
                url = channel["url"]
                key = url.lower().rstrip("/")
                if key in seen_urls:
                    continue
                name_key = channel["name"].lower()
                if seen_names.get(name_key, 0) >= 3:  # allow a couple of regional duplicates
                    continue
                seen_urls.add(key)
                seen_names[name_key] = seen_names.get(name_key, 0) + 1
                channel["group_key"] = classify(channel)
                channels.append(channel)
                kept += 1
            print(f"  {source['name']:<12} parsed {len(parsed):>4}  kept {kept:>4}")

        found = len(channels)
        print(f"De-duplicated to {found} unique channel URLs.")

        if args.no_check:
            alive = channels
            print("Liveness check skipped (--no-check).")
        else:
            print(f"Testing {found} streams with {args.workers} workers, {args.timeout}s timeout…")
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                futures = [pool.submit(is_alive, channel, args.timeout) for channel in channels]
                done = 0
                for future in as_completed(futures):
                    channel, ok, _reason = future.result()
                    done += 1
                    if done % 200 == 0:
                        print(f"  … {done}/{found} tested, {len(alive)} alive")
                    if ok:
                        channel["status"] = "ok"
                        alive.append(channel)

            if channels:
                ratio = 100.0 * len(alive) / found
                print(f"Alive: {len(alive)}/{found} = {ratio:.1f}%")
                if ratio < args.min_alive:
                    sys.exit(
                        f"ABORT: only {ratio:.1f}% of streams answered (floor {args.min_alive}%). "
                        "The runner is probably geo-blocked; nothing was written, the last good playlist is "
                        "untouched. Re-run from your own network, or pass --min-alive 0 to override."
                    )

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    groups: dict[str, list[dict]] = {key: [] for key, _ in GROUPS}
    for channel in alive:
        groups.setdefault(channel["group_key"], []).append(channel)

    write_m3u(OUT_DIR / "all.m3u", alive, "All working channels")
    for key, label in GROUPS:
        write_m3u(OUT_DIR / f"{key}.m3u", groups.get(key, []), f"{label} channels", label)

    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [source["name"] for source in config["sources"]],
        "found": found,
        "alive": len(alive),
        "counts": {key: len(items) for key, items in groups.items()},
        "channels": [
            {
                "name": channel["name"],
                "group": channel["group_key"],
                "url": channel["url"],
                "tvg_id": channel.get("tvg_id", ""),
                "logo": channel.get("logo", ""),
                "language": channel.get("language", ""),
                "country": channel.get("country", ""),
                "source": channel["source"],
                "source_genre": channel.get("source_genre", ""),
            }
            for channel in sorted(alive, key=lambda item: (item["group_key"], item["name"].lower()))
        ],
    }
    (OUT_DIR / "channels.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )

    splice_readme(render_readme({"alive": len(alive), "found": found, "checked_at": now}, groups))

    print("\nGroups:")
    for key, label in GROUPS:
        print(f"  {label:<14} {len(groups.get(key, [])):>4}")
    print(f"\nWrote iptv/all.m3u + {len(GROUPS)} group files + iptv/channels.json")


if __name__ == "__main__":
    main()
