#!/usr/bin/env python3
"""Sync public GitHub repositories matching a search query into a grouped index.

Reads   : config.json
Writes  : data/repos.json, data/repos.csv, docs/data/repos.json
          and the block between the AUTO-GENERATED markers in README.md

Usage:
    python scripts/fetch_repos.py                 # anonymous (10 search req/min)
    python scripts/fetch_repos.py --token <PAT>   # 30 search req/min
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
DATA_DIR = ROOT / "data"
DOCS_DATA_DIR = ROOT / "docs" / "data"
README_PATH = ROOT / "README.md"

BEGIN = "<!-- BEGIN:AUTO-GENERATED (do not edit by hand) -->"
END = "<!-- END:AUTO-GENERATED -->"

API_SEARCH = "https://api.github.com/search/repositories"
USER_AGENT = "tapmad-repo-hub/1.0"

STALE_DAYS = 180


# --------------------------------------------------------------------------- #
# GitHub
# --------------------------------------------------------------------------- #
def api_get(url: str, token: str | None, attempts: int = 3) -> dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    last_error = ""
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read()[:300].decode("utf-8", "replace")
            last_error = f"HTTP {exc.code}: {body}"
            if exc.code in (403, 429):
                time.sleep(20 * (attempt + 1))
            elif exc.code >= 500:
                time.sleep(5 * (attempt + 1))
            else:
                break
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = str(exc)
            time.sleep(5 * (attempt + 1))

    sys.exit(f"ERROR: GitHub API request failed -> {last_error}")


def search_all(cfg: dict, token: str | None) -> tuple[list[dict], int, list[str]]:
    per_page = int(cfg.get("per_page", 100))
    max_pages = int(cfg.get("max_pages", 10))
    queries = cfg.get("queries") or [cfg["query"]]

    collected: list[dict] = []
    seen: set[str] = set()
    total_reported = 0
    complete_queries: list[str] = []

    for query in queries:
        page = 1
        fetched = 0
        while page <= max_pages:
            params = urllib.parse.urlencode(
                {"q": query, "per_page": per_page, "sort": "updated", "order": "desc", "page": page}
            )
            payload = api_get(f"{API_SEARCH}?{params}", token)
            total_reported = max(total_reported, int(payload.get("total_count", 0)))
            items = payload.get("items") or []
            fetched += len(items)

            for item in items:
                key = item["full_name"].lower()
                if key not in seen:
                    seen.add(key)
                    collected.append(item)

            if len(items) < per_page:
                complete_queries.append(query)
                break
            page += 1
            time.sleep(2 if token else 7)

        if page > max_pages:
            print(f"WARNING: '{query}' hit max_pages={max_pages}; results truncated.", file=sys.stderr)

    return collected, total_reported, complete_queries


# --------------------------------------------------------------------------- #
# Classification
# --------------------------------------------------------------------------- #
def classify(item: dict, cfg: dict) -> tuple[str, str]:
    """Return (category_key, reason). Overrides win, then keyword scoring."""
    overrides = {k.lower(): v for k, v in (cfg.get("overrides") or {}).items()}
    full_name = item["full_name"]
    if full_name.lower() in overrides:
        return overrides[full_name.lower()], "override"

    haystack = " ".join(
        [
            item.get("name") or "",
            item.get("description") or "",
            " ".join(item.get("topics") or []),
        ]
    ).lower()

    best_key, best_score = "other", 0
    for category in cfg["categories"]:
        keywords = category.get("keywords") or []
        score = sum(1 for keyword in keywords if keyword in haystack)
        if score > best_score:
            best_key, best_score = category["key"], score
    return best_key, f"keyword x{best_score}" if best_score else "no-match"


# --------------------------------------------------------------------------- #
# Records
# --------------------------------------------------------------------------- #
def normalize(item: dict, category: str, reason: str, now: datetime,
              previous: dict[str, dict]) -> dict:
    license_info = item.get("license") or {}
    created = item.get("created_at")
    first_seen = previous.get(item["full_name"].lower(), {}).get("first_seen") or now.strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "full_name": item["full_name"],
        "owner": item["owner"]["login"],
        "name": item["name"],
        "html_url": item["html_url"],
        "description": (item.get("description") or "").strip(),
        "category": category,
        "category_reason": reason,
        "language": item.get("language"),
        "stars": item.get("stargazers_count", 0),
        "forks": item.get("forks_count", 0),
        "open_issues": item.get("open_issues_count", 0),
        "watchers": item.get("watchers_count", 0),
        "size_kb": item.get("size", 0),
        "is_fork": bool(item.get("fork")),
        "archived": bool(item.get("archived")),
        "is_empty": item.get("size", 0) == 0,
        "is_template": bool(item.get("is_template")),
        "license": None if not license_info else license_info.get("spdx_id") or license_info.get("key"),
        "topics": item.get("topics") or [],
        "default_branch": item.get("default_branch"),
        "homepage": item.get("homepage") or "",
        "created_at": created,
        "updated_at": item.get("updated_at"),
        "pushed_at": item.get("pushed_at"),
        "first_seen": first_seen,
        "last_seen": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def flags(repo: dict, now: datetime, new_names: set[str] | None = None) -> str:
    marks = []
    if new_names and repo["full_name"].lower() in new_names:
        marks.append("new")

    pushed = repo.get("pushed_at")
    if pushed:
        try:
            when = datetime.strptime(pushed, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if now - when > timedelta(days=STALE_DAYS):
                marks.append("stale")
        except ValueError:
            pass

    if repo.get("is_empty"):
        marks.append("empty")
    if repo.get("archived"):
        marks.append("archived")
    if repo.get("is_fork"):
        marks.append("fork")
    return " ".join(marks)


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def cell(text: str, limit: int = 110) -> str:
    flat = " ".join((text or "").split()).replace("|", "\\|")
    if not flat:
        return "—"
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def day(value: str | None) -> str:
    return value[:10] if value else "—"


def render_markdown(repos: list[dict], cfg: dict, meta: dict, now: datetime) -> str:
    categories = cfg["categories"]
    new_names = {name.lower() for name in (meta.get("new_since_last_sync") or [])}
    counts = {category["key"]: 0 for category in categories}
    for repo in repos:
        counts[repo["category"]] = counts.get(repo["category"], 0) + 1

    out: list[str] = []
    out.append(BEGIN)
    out.append("")
    out.append("## 📊 Snapshot")
    out.append("")
    out.append("| Metric | Value |")
    out.append("| --- | --- |")
    out.append(f"| Repositories found by GitHub search | **{meta['total_count']}** |")
    out.append(f"| Repositories indexed here | **{len(repos)}** |")
    out.append(f"| Groups | {len([c for c in categories if counts.get(c['key'])])} |")
    out.append(f"| Last sync (UTC) | `{now.strftime('%Y-%m-%d %H:%M')}` |")
    out.append(f"| Query | `{meta['query']}` |")
    out.append("")

    out.append("### Groups at a glance")
    out.append("")
    out.append("| Group | Repos | Jump |")
    out.append("| --- | ---: | --- |")
    for category in categories:
        key = category["key"]
        label = f"{category['icon']} {category['title']}"
        out.append(f"| {label} | {counts.get(key, 0)} | [open](#{anchor(category)}) |")
    out.append("")

    for category in categories:
        key = category["key"]
        rows = sorted(
            (repo for repo in repos if repo["category"] == key),
            key=lambda repo: (-repo["stars"], repo["full_name"].lower()),
        )
        out.append(f"## {category['icon']} {category['title']} <a id=\"{anchor(category)}\"></a>")
        out.append("")
        out.append(f"*{category['blurb']}* — **{counts.get(key, 0)}** repo(s)")
        out.append("")
        if not rows:
            out.append("_Nothing in this group right now._")
            out.append("")
            continue

        out.append("| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |")
        out.append("| ---: | --- | --- | --- | ---: | ---: | --- | --- |")
        for index, repo in enumerate(rows, start=1):
            name = repo["full_name"]
            out.append(
                "| {i} | [{name}]({url}) | {desc} | {lang} | {stars} | {forks} | {pushed} | {notes} |".format(
                    i=index,
                    name=name,
                    url=repo["html_url"],
                    desc=cell(repo["description"]),
                    lang=repo["language"] or "—",
                    stars=repo["stars"],
                    forks=repo["forks"],
                    pushed=day(repo["pushed_at"]),
                    notes=flags(repo, now, new_names) or "—",
                )
            )
        out.append("")

    out.append("---")
    out.append("")
    out.append(f"<sub>Auto-generated by `scripts/fetch_repos.py` on {now.strftime('%Y-%m-%d %H:%M UTC')}. "
               f"Source search: <https://github.com/search?q={urllib.parse.quote(meta['query'])}&type=repositories></sub>")
    out.append("")
    out.append(END)
    return "\n".join(out)


def anchor(category: dict) -> str:
    slug = "".join(ch if ch.isalnum() else "-" for ch in category["title"].lower())
    while "--" in slug:
        slug = slug.replace("--", "-")
    return category["key"] + "-" + slug.strip("-")


def write_readme(block: str) -> None:
    if README_PATH.exists():
        current = README_PATH.read_text(encoding="utf-8")
    else:
        current = "# Repository index\n"

    if BEGIN in current and END in current:
        head = current.split(BEGIN)[0]
        tail = current.split(END, 1)[1]
        updated = head + block + tail
    else:
        updated = current.rstrip() + "\n\n" + block + "\n"

    README_PATH.write_text(updated, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Sync a grouped GitHub repository index.")
    parser.add_argument("--token", default=None, help="GitHub token (optional, raises rate limit)")
    parser.add_argument("--query", default=None, help="Override the search query from config.json")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if args.query:
        cfg["queries"] = [args.query]

    now = datetime.now(timezone.utc)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)

    previous: dict[str, dict] = {}
    existing = DATA_DIR / "repos.json"
    if existing.exists():
        try:
            previous = {
                repo["full_name"].lower(): repo
                for repo in json.loads(existing.read_text(encoding="utf-8")).get("repos", [])
            }
        except (json.JSONDecodeError, KeyError, TypeError):
            print("WARNING: existing data/repos.json unreadable; starting fresh.", file=sys.stderr)

    print("Searching GitHub: " + ", ".join(cfg["queries"]))
    items, total_count, _ = search_all(cfg, args.token)
    print(f"  GitHub reports {total_count} match(es); received {len(items)}.")

    repos = []
    for item in items:
        category, reason = classify(item, cfg)
        repos.append(normalize(item, category, reason, now, previous))

    valid_keys = {category["key"] for category in cfg["categories"]}
    for repo in repos:
        if repo["category"] not in valid_keys:
            print(f"WARNING: unknown category '{repo['category']}' for {repo['full_name']} -> other", file=sys.stderr)
            repo["category"] = "other"

    repos.sort(key=lambda repo: (repo["category"], -repo["stars"], repo["full_name"].lower()))

    new_names = {repo["full_name"].lower() for repo in repos} - set(previous)
    gone_names = set(previous) - {repo["full_name"].lower() for repo in repos}
    if not previous:
        # First ever sync: there is no "previous" to compare against.
        new_names = set()

    payload = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "query": cfg["queries"][0],
        "queries": cfg["queries"],
        "total_count": total_count,
        "indexed": len(repos),
        "groups": [
            {
                "key": category["key"],
                "icon": category["icon"],
                "title": category["title"],
                "blurb": category["blurb"],
            }
            for category in cfg["categories"]
        ],
        "counts": {
            category["key"]: sum(1 for repo in repos if repo["category"] == category["key"])
            for category in cfg["categories"]
        },
        "new_since_last_sync": sorted(new_names),
        "dropped_since_last_sync": sorted(gone_names),
        "repos": repos,
    }

    for target in (DATA_DIR / "repos.json", DOCS_DATA_DIR / "repos.json"):
        target.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )

    columns = [
        "full_name", "category", "description", "language", "stars", "forks", "open_issues",
        "created_at", "updated_at", "pushed_at", "first_seen", "archived", "is_fork",
        "is_empty", "license", "size_kb", "topics", "html_url",
    ]
    with (DATA_DIR / "repos.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for repo in repos:
            row = dict(repo)
            row["topics"] = " ".join(repo["topics"])
            writer.writerow(row)

    write_readme(render_markdown(repos, cfg, payload, now))

    print(f"Indexed {len(repos)} repos across {len(payload['counts'])} groups.")
    print(f"  new: {len(new_names)}  dropped: {len(gone_names)}")
    print("Wrote data/repos.json, data/repos.csv, docs/data/repos.json, README.md")


if __name__ == "__main__":
    main()
