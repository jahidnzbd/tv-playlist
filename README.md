# 📡 Live TV — grouped playlist with auto dead-link cleanup

Two things live in this repo:

1. **`iptv/`** — one merged M3U playlist, split into **Sports · Bangla · Hindi · English · News · Movies · Kids · Music · Religious · Other**, dead links dropped automatically, rebuilt every 6 hours. This is the part you paste into a player as a URL.
2. **`data/repos.json`** — the grouped index of every GitHub repo matching the `tapmad` search (part 2, further down).

---

## ▶️ The raw link

```
https://raw.githubusercontent.com/<your-user>/<repo>/main/iptv/all.m3u
```

Per-group files: `iptv/sports.m3u`, `iptv/bangla.m3u`, `iptv/hindi.m3u`, `iptv/english.m3u`,
`iptv/news.m3u`, `iptv/movies.m3u`, `iptv/kids.m3u`, `iptv/music.m3u`, `iptv/religious.m3u`, `iptv/other.m3u`.

Paste the URL where your player asks for a playlist:

| Player | Where |
| --- | --- |
| VLC (desktop) | Media → Open Network Stream → paste the raw URL |
| TiviMate | Add playlist → M3U playlist → enter URL |
| OTT Navigator | Playlists → + → M3U URL |
| IPTV Smarters | Login → M3U URL |
| Kodi (PVR IPTV Simple Client) | M3U Play List URL |

Individual channels can still be blocked by whoever runs them; the repo itself doesn't geo-lock anything.

## ⚠️ Why Tapmad's own streams are not aggregated here

The `Tapmad_Auto_Update_Playlist`-style repos are not channel lists. Each holds **1–6 live-event URLs** on
`tencent-cdn.tapmad.com` / `*.akamaized.net` with per-session tokens, and their own notes say where those come
from — one repo credits *"Shuvo vai for contributing his premium Tapmad account"*. Republishing a paid OTT
service's tokenised feeds is paywall circumvention and copyright infringement, so this repo does not merge,
re-host or redistribute them.

Everything under `iptv/` instead comes from the [iptv-org](https://github.com/iptv-org/iptv) open project —
free-to-air channels that are already publicly listed. Change `iptv/sources.json` to use a different mix.

Measured on the public index (11,431 channels): **Toffee 0**, **Tapmad 0**, **Banglalink/Rabbithole 0**,
**Ayna 33**. That is why only Ayna has a platform bucket — there is no publicly accessible Toffee or Tapmad
feed to group. Their apps stream DRM/account-bound manifests, so they cannot be included at all.

## 🔁 How the update works

| Job | Schedule | What it does |
| --- | --- | --- |
| `sync-playlist.yml` | every 6 h (`:30`) | re-merges the sources, re-tests every stream, drops the dead ones, commits |
| `update.yml` | every 6 h (`:00`) | re-runs the `tapmad` repo search and refreshes the index in part 2 |

A stream counts as **alive** only if it answers `200/206` and returns an HLS manifest (`#EXTM3U` / `#EXT-X-`).
HTML error pages, 403/404s and timeouts are dropped. If a run finds fewer than 25% alive it **aborts without
writing** — that only happens when the runner itself is geo-blocked, and it keeps the last good playlist intact.

## 🛠️ Run it locally

```bash
python scripts/build_playlist.py                  # merge + test everything
python scripts/build_playlist.py --no-check       # skip testing (seconds, keeps all)
python scripts/build_playlist.py --from-cache     # re-group/rewrite the .m3u from channels.json only
python scripts/build_playlist.py --workers 64 --timeout 8
python scripts/fetch_repos.py                     # refresh the repo index
```

Python 3.9+, standard library only. Testing ~4,000 streams takes a few minutes, and running it from your own
network is more accurate than a US datacenter runner because some broadcasters block cloud IPs.

## 🧭 How the groups are chosen

`scripts/build_playlist.py` decides in this order:

0. **ayna** — the stream is served from `aynaott` / `aynascope`, so it gets its own platform bucket
   (provider beats language). Add another platform by putting `("key", "Label")` in `GROUPS` and the domain in
   `PROVIDERS`; nothing else needs changing.
1. **sports** — sport keywords in the name/genre, or the sports source
2. **bangla** — country `bd` or Bengali language
3. **hindi** — country `in` or Hindi language
4. **english** — `us/gb/au/ca/nz/ie` or English language
5. then **news / movies / kids / music / religious** by name keywords (international leftovers)
6. everything else → **other**

Country comes from the tvg-id suffix (`AnandaTV.bd@SD` → `bd`). Keywords and order are plain tuples at the top
of the script — edit them and the next run re-groups everything.

## 📁 Files

| Path | Purpose |
| --- | --- |
| `iptv/sources.json` | Which public indexes to merge (edit to add/remove sources) |
| `iptv/all.m3u` | Every working channel, grouped — the raw-link target |
| `iptv/<group>.m3u` | One file per group |
| `iptv/channels.json` | Every live channel with group, language, country, logo, source |
| `scripts/build_playlist.py` | Merge → de-duplicate → test → group → write |
| `scripts/fetch_repos.py` | The GitHub `tapmad` search → grouped repo index |
| `config.json` | Repo-index groups, keyword rules, per-repo overrides |
| `data/repos.json` · `data/repos.csv` | Repo index data |
| `docs/index.html` | Searchable dashboard for the repo index (GitHub Pages) |

<!-- BEGIN:PLAYLIST (auto-generated) -->

## 📡 Grouped playlist (raw links)

**2982 working channels** out of 4049 found (1067 dead links dropped) · checked 2026-12-11 05:09 UTC · auto-refreshed every 6 hours.

| Group | Channels | Raw link (paste into any IPTV player) |
| --- | ---: | --- |
| **Everything** | 2982 | `iptv/all.m3u` |
| ⚽ Sports | 317 | `iptv/sports.m3u` |
| 🟣 Ayna | 2 | `iptv/ayna.m3u` |
| 🇧🇩 Bangla | 70 | `iptv/bangla.m3u` |
| 🇮🇳 Hindi | 726 | `iptv/hindi.m3u` |
| 🌍 English | 500 | `iptv/english.m3u` |
| 📰 News | 428 | `iptv/news.m3u` |
| 🎬 Movies | 277 | `iptv/movies.m3u` |
| 🧸 Kids | 176 | `iptv/kids.m3u` |
| 🎵 Music | 445 | `iptv/music.m3u` |
| 🕌 Religious | 10 | `iptv/religious.m3u` |
| 📦 Other | 31 | `iptv/other.m3u` |

> On GitHub, the raw form is `https://raw.githubusercontent.com/<your-user>/<this-repo>/main/iptv/all.m3u` — that is the URL you paste as a playlist/M3U source in VLC, TiviMate, OTT Navigator or IPTV Smarters.

<!-- END:PLAYLIST -->

---

# 🔎 Part 2 — the `tapmad` repository index

A grouped, always-fresh index of every public GitHub repository matching
[`tapmad`](https://github.com/search?q=tapmad&type=repositories), so you don't have to re-scroll the search page.

- **Auto-updating** — re-runs the exact same search every 6 hours.
- **Grouped** — playlists/IPTV, clones, admin panels, data & case studies, tools, unclassified.
- **Machine-readable** — `data/repos.json`, `data/repos.csv`.
- **New-repo watch** — `new_since_last_sync` / `dropped_since_last_sync`.
- **Dashboard** — `docs/index.html` (Pages: branch `main`, folder `/docs`).

Flags in the tables: `new` (appeared in the latest sync), `stale` (no push for 180+ days), `empty`, `archived`, `fork`.
`srhady/tapmad-bd` and `tuhinsaem/tapmad-bd` carry no description, so they sit in **Other** — pin them in
`config.json → overrides` once you know what they are.

<!-- BEGIN:AUTO-GENERATED (do not edit by hand) -->

## 📊 Snapshot

| Metric | Value |
| --- | --- |
| Repositories found by GitHub search | **39** |
| Repositories indexed here | **39** |
| Groups | 6 |
| Last sync (UTC) | `2026-12-11 04:19` |
| Query | `tapmad` |

### Groups at a glance

| Group | Repos | Jump |
| --- | ---: | --- |
| 📺 Auto-Update Playlists & IPTV Aggregators | 7 | [open](#playlists-auto-update-playlists-iptv-aggregators) |
| 🎨 Website & App Clones | 16 | [open](#clones-website-app-clones) |
| 🛠️ Admin Panels & Dashboards | 4 | [open](#admin-admin-panels-dashboards) |
| 📊 Data, Case Studies & Reconciliation | 4 | [open](#data-data-case-studies-reconciliation) |
| 🔧 Apps, Tools & Integrations | 6 | [open](#tools-apps-tools-integrations) |
| 📦 Other / Unclassified | 2 | [open](#other-other-unclassified) |

## 📺 Auto-Update Playlists & IPTV Aggregators <a id="playlists-auto-update-playlists-iptv-aggregators"></a>

*Repos that publish Tapmad channel/M3U lists and refresh them on their own.* — **7** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [azamstv00-cpu/Public_Iptv_Channels](https://github.com/azamstv00-cpu/Public_Iptv_Channels) | Single merged IPTV playlist aggregating channels from public playlists (AynaOTT, Tapmad, Fancode, Sony Liv, A… | Python | 10 | 2 | 2026-12-10 | — |
| 2 | [sm-monirulislam/Tapmad_Auto_Update_Playlist](https://github.com/sm-monirulislam/Tapmad_Auto_Update_Playlist) | — | — | 4 | 2 | 2026-12-11 | — |
| 3 | [bushmr263-ship-it/Tapmad_Auto_Update_Playlist](https://github.com/bushmr263-ship-it/Tapmad_Auto_Update_Playlist) | — | Python | 0 | 0 | 2026-12-10 | — |
| 4 | [ekakimanik/tapmad-auto-sports](https://github.com/ekakimanik/tapmad-auto-sports) | — | — | 0 | 0 | 2026-11-10 | — |
| 5 | [hoangcon1808/Tapmad_Auto_Update_Playlist](https://github.com/hoangcon1808/Tapmad_Auto_Update_Playlist) | — | — | 0 | 0 | 2026-05-30 | stale |
| 6 | [ryhanfxbd/Tapmad-Auto-Update](https://github.com/ryhanfxbd/Tapmad-Auto-Update) | — | — | 0 | 0 | 2026-12-10 | — |
| 7 | [stoneshoron/Tapmad](https://github.com/stoneshoron/Tapmad) | Auto Update by Tapmad App | — | 0 | 0 | 2025-10-21 | stale |

## 🎨 Website & App Clones <a id="clones-website-app-clones"></a>

*UI clones, practice builds and front-end experiments modelled on the Tapmad product.* — **16** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [mafgit/tapmad-clone](https://github.com/mafgit/tapmad-clone) | — | TypeScript | 1 | 0 | 2025-07-16 | stale |
| 2 | [aaqibanees/tapmad-task](https://github.com/aaqibanees/tapmad-task) | — | JavaScript | 0 | 0 | 2023-09-20 | stale |
| 3 | [amq001/tapmad](https://github.com/amq001/tapmad) | — | TypeScript | 0 | 0 | 2026-07-23 | — |
| 4 | [arr4gantt/tapmade](https://github.com/arr4gantt/tapmade) | — | — | 0 | 0 | 2025-03-04 | stale |
| 5 | [hmtdev0/tapmad-com-clone](https://github.com/hmtdev0/tapmad-com-clone) | — | JavaScript | 0 | 0 | 2025-04-23 | stale |
| 6 | [jibon02khan/Tapmad](https://github.com/jibon02khan/Tapmad) | — | — | 0 | 0 | 2026-05-01 | stale |
| 7 | [KaamalVN/TapMadness](https://github.com/KaamalVN/TapMadness) | — | JavaScript | 0 | 0 | 2025-07-03 | stale |
| 8 | [khizersh/tapmad-heroku](https://github.com/khizersh/tapmad-heroku) | — | JavaScript | 0 | 0 | 2022-02-14 | stale |
| 9 | [kiranfatima013/Tapmad_Project](https://github.com/kiranfatima013/Tapmad_Project) | — | JavaScript | 0 | 0 | 2022-12-22 | stale |
| 10 | [malianwer/tapmad_clone](https://github.com/malianwer/tapmad_clone) | — | JavaScript | 0 | 0 | 2024-05-13 | stale |
| 11 | [mujee7/TapMAD-Website](https://github.com/mujee7/TapMAD-Website) | We built a dynamic, user-friendly website using the MERN stack, where front-end is implemented in ReactJS and… | JavaScript | 0 | 1 | 2023-02-06 | stale |
| 12 | [pakistancricket4518-maker/tapmadpk](https://github.com/pakistancricket4518-maker/tapmadpk) | — | HTML | 0 | 0 | 2025-12-13 | stale |
| 13 | [Sachin-programs/tapmadi](https://github.com/Sachin-programs/tapmadi) | — | Java | 0 | 0 | 2026-08-30 | — |
| 14 | [sefruitlifeid-arch/tapmade](https://github.com/sefruitlifeid-arch/tapmade) | TapMade app site, support and privacy pages | CSS | 0 | 0 | 2026-10-31 | — |
| 15 | [Talha-TN/tapmad-clone](https://github.com/Talha-TN/tapmad-clone) | — | CSS | 0 | 0 | 2024-08-27 | stale |
| 16 | [tapmad-afk/tapmad](https://github.com/tapmad-afk/tapmad) | — | HTML | 0 | 0 | 2025-05-16 | stale |

## 🛠️ Admin Panels & Dashboards <a id="admin-admin-panels-dashboards"></a>

*Back-office tooling, dashboards and panel UIs built around Tapmad data.* — **4** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [saleem212/tapmadAdminDashboard](https://github.com/saleem212/tapmadAdminDashboard) | — | — | 1 | 0 | 2019-04-22 | stale empty |
| 2 | [khizersh/tapmad-dashboard](https://github.com/khizersh/tapmad-dashboard) | — | TypeScript | 0 | 0 | 2021-05-20 | stale |
| 3 | [muhammadsaleem212/adminPanelTapmad](https://github.com/muhammadsaleem212/adminPanelTapmad) | — | HTML | 0 | 0 | 2019-12-18 | stale |
| 4 | [muhammadsaleem212/tapmadAdminPanel](https://github.com/muhammadsaleem212/tapmadAdminPanel) | — | — | 0 | 0 | 2019-04-22 | stale empty |

## 📊 Data, Case Studies & Reconciliation <a id="data-data-case-studies-reconciliation"></a>

*Analytics work, payment reconciliation scripts and hiring case studies.* — **4** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [Mahmood18/tapmad_casestudy](https://github.com/Mahmood18/tapmad_casestudy) | — | Python | 0 | 0 | 2026-05-27 | stale |
| 2 | [nomi96/Tapmad_Case_Study](https://github.com/nomi96/Tapmad_Case_Study) | — | Python | 0 | 0 | 2026-06-04 | stale |
| 3 | [S-A-Ismail/tapmad-reconciliation](https://github.com/S-A-Ismail/tapmad-reconciliation) | — | Python | 0 | 0 | 2026-06-22 | — |
| 4 | [SyedImaz/tapmad-payments-reconciliation](https://github.com/SyedImaz/tapmad-payments-reconciliation) | — | — | 0 | 0 | 2026-06-02 | stale |

## 🔧 Apps, Tools & Integrations <a id="tools-apps-tools-integrations"></a>

*Native apps, MCP servers, anti-piracy platforms and internal portals.* — **6** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [Adiuk24/tapmad-anti-piracy](https://github.com/Adiuk24/tapmad-anti-piracy) | Production-ready anti-piracy platform for OTT live streaming content protection across multiple platforms | Python | 0 | 0 | 2025-09-23 | stale |
| 2 | [Adiuk24/tapmad-fb-mcp](https://github.com/Adiuk24/tapmad-fb-mcp) | Open-source MCP server for Meta Ads + Facebook Page + Instagram monitoring (Tapmad) | Python | 0 | 0 | 2026-09-17 | — |
| 3 | [Adiuk24/tapmad_career_portal](https://github.com/Adiuk24/tapmad_career_portal) | — | TypeScript | 0 | 0 | 2026-04-08 | stale |
| 4 | [pashanaeem/tampad](https://github.com/pashanaeem/tampad) | Tapmad TV source (iOS) | — | 0 | 0 | 2018-08-02 | stale empty |
| 5 | [pashanaeem/tapmad-ios](https://github.com/pashanaeem/tapmad-ios) | — | — | 0 | 0 | 2018-08-02 | stale empty |
| 6 | [tapanKr277/DevSearch](https://github.com/tapanKr277/DevSearch) | devsearch.tapmad.space | Python | 0 | 0 | 2025-07-19 | stale |

## 📦 Other / Unclassified <a id="other-other-unclassified"></a>

*No description or no confident keyword match. Add an entry to `overrides` in config.json to pin it.* — **2** repo(s)

| # | Repository | Description | Lang | ★ | Forks | Last push | Notes |
| ---: | --- | --- | --- | ---: | ---: | --- | --- |
| 1 | [srhady/tapmad-bd](https://github.com/srhady/tapmad-bd) | — | — | 0 | 0 | 2026-10-09 | — |
| 2 | [tuhinsaem/tapmad-bd](https://github.com/tuhinsaem/tapmad-bd) | — | — | 0 | 0 | 2026-08-15 | — |

---

<sub>Auto-generated by `scripts/fetch_repos.py` on 2026-12-11 04:19 UTC. Source search: <https://github.com/search?q=tapmad&type=repositories></sub>

<!-- END:AUTO-GENERATED -->
