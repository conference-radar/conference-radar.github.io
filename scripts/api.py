"""Static, AI-friendly API for Conference Radar.

build.py calls write_api() after writing conferences.json. It adds small, pre-filtered JSON/CSV files and an
llms.txt guide, so that an AI agent (or a script) can answer questions such as "CORE B or better security
venues whose notification comes before April" by fetching one small file instead of the 16 MB
conferences.json.

Dates are estimated exactly as the site does in site/app.js (prepare()): when a venue has no announced
submission deadline in the future, the latest edition's dates are shifted by whole years and marked
estimated. Venues marked paused (no next edition expected) or irregular get no estimate. Keep the two in step.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from pathlib import Path

# Must match TZ and LOCAL_TZ in site/app.js (offsets in minutes).
TZ = {
    "AoE": -720, "UTC": 0, "GMT": 0, "JST": 540, "KST": 540, "CET": 60, "CEST": 120, "WET": 0, "WEST": 60,
    "EET": 120, "EEST": 180, "PST": -480, "PDT": -420, "MST": -420, "MDT": -360, "EST": -300, "EDT": -240,
    "IST": 330, "SGT": 480, "HKT": 480, "AEST": 600, "AEDT": 660, "ICT": 420, "WIB": 420,
}
LOCAL_TZ = {"korea": "KST", "japan": "JST", "china": "UTC+8", "taiwan": "UTC+8"}
OFFSET_RE = re.compile(r"^(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$")
SUB = ("abstract", "submission")
API_VERSION = 1

# Repeated in every JSON file, so that a copy taken from the API still carries its terms (see README, License).
LICENSE_NOTE = ("Data: CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/), credit Conference Radar with a "
                "link. Commercial use needs permission: jongmin@jaist.ac.jp. CORE and CCF ranks are not covered.")

# CORE rank -> file slug. Everything else (C, national, unranked, missing) goes to core/other.json.
CORE_SLUGS = {"A*": "a-star", "A": "a", "B": "b", "C": "c"}
CORE_ORDER = {"A*": 0, "A": 1, "B": 2, "C": 3}

CSV_FIELDS = ["id", "name", "core", "ccf", "tier", "type", "areas", "region", "proceedings",
              "abstract", "submission", "notification", "conference_start", "conference_end", "location",
              "estimated", "tentative", "website"]


# ---------------------------------------------------------------------------------------------- dates

def tz_minutes(tz: str | None) -> int:
    if not tz:
        return TZ["AoE"]
    if tz in TZ:
        return TZ[tz]
    m = OFFSET_RE.match(tz)
    if not m:
        return TZ["AoE"]
    return (-1 if m.group(1) == "-" else 1) * (int(m.group(2)) * 60 + int(m.group(3) or 0))


def instant(date: str, time: str | None, tz: str | None) -> dt.datetime:
    """The UTC moment a deadline closes (23:59 in its time zone when no time is given)."""
    hh, mm = (time or "23:59").split(":")
    local = dt.datetime.fromisoformat(f"{date}T{int(hh):02d}:{int(mm):02d}").replace(tzinfo=dt.timezone.utc)
    return local - dt.timedelta(minutes=tz_minutes(tz))


def shift_years(iso: str, n: int) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    y += n
    leap = (y % 4 == 0 and y % 100 != 0) or y % 400 == 0
    if m == 2 and d == 29 and not leap:
        d = 28
    return f"{y:04d}-{m:02d}-{d:02d}"


def default_tz(c: dict) -> str:
    if c.get("tier") == "domestic" and c.get("region") in LOCAL_TZ:
        return LOCAL_TZ[c["region"]]
    return "AoE"


def next_month(months: list[int], now: dt.datetime) -> str | None:
    """'YYYY-MM' of the first listed month that has not ended yet."""
    best = None
    for m in months:
        for y in range(now.year - 1, now.year + 3):
            month_end = dt.datetime(y + (m == 12), m % 12 + 1, 1, 12, tzinfo=dt.timezone.utc)
            if month_end < now:
                continue
            if best is None or month_end < best[0]:
                best = (month_end, f"{y:04d}-{m:02d}")
    return best[1] if best else None


# ---------------------------------------------------------------------------------------------- cycles

def _deadline(c: dict, d: dict, *, estimated: bool, tentative: bool, shift: int = 0) -> dict:
    date = shift_years(d["date"], shift) if shift else d["date"]
    tz_used = d.get("tz") or default_tz(c)
    return {
        "kind": d["kind"], "date": date, "time": d.get("time"), "tz": d.get("tz"), "tz_assumed": None if d.get("tz") else tz_used,
        "label": d.get("label"), "closes_utc": instant(date, d.get("time"), tz_used).strftime("%Y-%m-%dT%H:%MZ"),
        "estimated": estimated, "tentative": tentative,
    }


def timeline(c: dict, now: dt.datetime) -> dict:
    """Announced plus estimated items for one venue, as the site shows them (site/app.js prepare())."""
    step = 2 if c.get("frequency") == "biennial" else 1
    estimate = not c.get("paused") and c.get("frequency") != "irregular"
    groups = []  # one per edition: {year, label, start, end, location, url, estimated, tentative, based_on, deadlines}
    for ed in c["editions"]:
        tentative = ed.get("status") == "tentative"
        groups.append({
            "year": ed["year"], "label": ed.get("label"), "start": ed.get("start"), "end": ed.get("end"),
            "location": ed.get("location"), "url": ed.get("url"), "estimated": False, "tentative": tentative,
            "based_on": None,
            "deadlines": [_deadline(c, d, estimated=False, tentative=tentative) for d in ed["deadlines"]],
        })

    def closes(d):
        return dt.datetime.strptime(d["closes_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)

    has_future_sub = any(d["kind"] in SUB and closes(d) >= now for g in groups for d in g["deadlines"])
    with_subs = [e for e in c["editions"] if any(d["kind"] in SUB for d in e["deadlines"])]
    next_deadline_month = None
    if estimate and not has_future_sub and with_subs:
        src = with_subs[-1]
        last = [d for d in src["deadlines"] if d["kind"] in SUB][-1]
        tz_last = last.get("tz") or default_tz(c)
        k = step
        while instant(shift_years(last["date"], k), last.get("time"), tz_last) < now:
            k += step
        year = src["year"] + k
        actual_same_year = any(e["year"] == year and e.get("start") for e in c["editions"])
        groups.append({
            "year": year, "label": None,
            "start": shift_years(src["start"], k) if src.get("start") and not actual_same_year else None,
            "end": shift_years(src.get("end") or src["start"], k) if src.get("start") and not actual_same_year else None,
            "location": None, "url": None, "estimated": True, "tentative": False, "based_on": src["year"],
            "deadlines": [_deadline(c, d, estimated=True, tentative=False, shift=k) for d in src["deadlines"]],
        })
    elif estimate and not has_future_sub and c["typical"].get("deadline_months"):
        next_deadline_month = next_month(c["typical"]["deadline_months"], now)

    next_conference_month = None
    has_future_conf = any(
        g.get("start") and dt.datetime.fromisoformat(g["end"] or g["start"]).replace(tzinfo=dt.timezone.utc)
        + dt.timedelta(days=1) > now for g in groups)
    if estimate and not has_future_conf:
        with_conf = [e for e in c["editions"] if e.get("start")]
        if with_conf:
            src = with_conf[-1]
            k = step
            while (dt.datetime.fromisoformat(shift_years(src.get("end") or src["start"], k))
                   .replace(tzinfo=dt.timezone.utc) + dt.timedelta(days=1)) < now:
                k += step
            year = src["year"] + k
            target = next((g for g in groups if g["estimated"] and g["year"] == year and not g["start"]), None)
            if target is None:
                target = {"year": year, "label": None, "start": None, "end": None, "location": None, "url": None,
                          "estimated": True, "tentative": False, "based_on": src["year"], "deadlines": []}
                groups.append(target)
            target["start"] = shift_years(src["start"], k)
            target["end"] = shift_years(src.get("end") or src["start"], k)
        elif c["typical"].get("conference_months"):
            next_conference_month = next_month(c["typical"]["conference_months"], now)

    return {"editions": groups, "next_deadline_month": next_deadline_month,
            "next_conference_month": next_conference_month}


def cycles(c: dict, tl: dict) -> list[dict]:
    """One row per submission round: abstract, submission, the notification that answers it, conference."""
    rows = []
    # Conference dates estimated separately (edition announced without dates): use them for that year's rounds.
    dated = {}
    for g in tl["editions"]:
        if g.get("start"):
            dated.setdefault(g["year"], []).append(g)
    for g in tl["editions"]:
        same_year = sorted(dated.get(g["year"], []), key=lambda x: x["estimated"])  # announced dates first
        conf = g if g.get("start") else (same_year[0] if same_year else None)
        ds = sorted(g["deadlines"], key=lambda d: d["closes_utc"])
        subs = [d for d in ds if d["kind"] == "submission"] or [d for d in ds if d["kind"] == "abstract"]
        notifs = [d for d in ds if d["kind"] == "notification"]
        prev = ""
        for s in subs:
            abstract = None
            if s["kind"] == "submission":
                before = [d for d in ds if d["kind"] == "abstract" and d["date"] <= s["date"]]
                same = [d for d in before if d["label"] and s["label"] and d["label"] == s["label"]]
                between = [d for d in before if d["date"] > prev]
                abstract = same[-1] if same else (between[0] if between else None)
            later = [n for n in notifs if n["date"] >= s["date"]]
            same = [n for n in later if n["label"] and s["label"] and n["label"] == s["label"]]
            notif = (same or later or [None])[0]
            rows.append({
                "id": c["id"], "name": c["name"], "full_name": c["full_name"],
                "core": c["rank"].get("core"), "ccf": c["rank"].get("ccf"), "tier": c["tier"], "type": c["type"],
                "areas": c["areas"], "region": c["region"], "proceedings": c.get("proceedings"),
                "edition": g["year"], "label": s["label"],
                "abstract": abstract["date"] if abstract else None,
                "abstract_closes_utc": abstract["closes_utc"] if abstract else None,
                "submission": s["date"], "submission_time": s["time"], "submission_tz": s["tz"] or s["tz_assumed"],
                "submission_closes_utc": s["closes_utc"],
                "notification": notif["date"] if notif else None,
                "conference_start": conf["start"] if conf else None, "conference_end": conf["end"] if conf else None,
                "conference_estimated": bool(conf and conf["estimated"]), "location": g["location"],
                "estimated": g["estimated"], "based_on": g["based_on"], "tentative": g["tentative"],
                "website": g.get("url") or c["links"].get("website"),
            })
            prev = s["date"]
    rows.sort(key=lambda r: r["submission_closes_utc"])
    return rows


# ---------------------------------------------------------------------------------------------- summary

def summary(c: dict, tl: dict, rows: list[dict], now_iso: str) -> dict:
    """Compact per-venue line: rank, areas and the next open submission round."""
    def next_close(r):  # the abstract closes first when there is one and it is still open
        return min(x for x in (r.get("abstract_closes_utc"), r["submission_closes_utc"]) if x and x >= now_iso)

    nxt = min((r for r in rows if r["submission_closes_utc"] >= now_iso), key=next_close, default=None)
    conf = None
    for g in tl["editions"]:
        if g.get("start") and (g["end"] or g["start"]) >= now_iso[:10]:
            conf = g
            break
    return {
        "id": c["id"], "name": c["name"], "full_name": c["full_name"],
        "core": c["rank"].get("core"), "ccf": c["rank"].get("ccf"), "tier": c["tier"], "type": c["type"],
        "areas": c["areas"], "region": c["region"], "proceedings": c.get("proceedings"),
        "next": {
            "abstract": nxt["abstract"] if nxt else None,
            "submission": nxt["submission"] if nxt else None,
            "submission_closes_utc": nxt["submission_closes_utc"] if nxt else None,
            "notification": nxt["notification"] if nxt else None,
            "submission_month": None if nxt else tl["next_deadline_month"],
            "estimated": bool(nxt and nxt["estimated"]) or (not nxt and bool(tl["next_deadline_month"])),
            "tentative": bool(nxt and nxt["tentative"]),
        },
        "conference": {
            "start": conf["start"] if conf else None, "end": conf["end"] if conf else None,
            "location": conf["location"] if conf else None,
            "month": None if conf else tl["next_conference_month"],
            "estimated": bool(conf and conf["estimated"]) or (not conf and bool(tl["next_conference_month"])),
        },
        "paused": c.get("paused"),
        "website": c["links"].get("website"),
        "detail": f"api/v1/venues/{c['id']}.json",
    }


def to_csv(items: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    for s in items:
        n, cf = s["next"], s["conference"]
        w.writerow({
            "id": s["id"], "name": s["name"], "core": s["core"] or "", "ccf": s["ccf"] or "", "tier": s["tier"],
            "type": s["type"], "areas": " ".join(s["areas"]), "region": s["region"],
            "proceedings": s["proceedings"] or "", "abstract": n["abstract"] or "",
            "submission": n["submission"] or (n["submission_month"] or ""), "notification": n["notification"] or "",
            "conference_start": cf["start"] or (cf["month"] or ""), "conference_end": cf["end"] or "",
            "location": cf["location"] or "", "estimated": "yes" if n["estimated"] else "",
            "tentative": "yes" if n["tentative"] else "", "website": s["website"] or "",
        })
    return buf.getvalue()


ROUND_FIELDS = ["id", "name", "core", "ccf", "tier", "type", "areas", "region", "proceedings", "edition", "label",
                "abstract", "submission", "submission_closes_utc", "notification", "conference_start",
                "conference_end", "location", "estimated", "tentative", "website"]


def rounds_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=ROUND_FIELDS, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(dict({k: ("" if r.get(k) is None else r[k]) for k in ROUND_FIELDS},
                        areas=" ".join(r["areas"]), estimated="yes" if r["estimated"] else "",
                        tentative="yes" if r["tentative"] else ""))
    return buf.getvalue()


def rank_key(s: dict):
    n = s["next"]
    return (CORE_ORDER.get(s["core"] or "", 9), n["submission_closes_utc"] or "9999", s["name"].lower())


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------------------------------------------------------------------------------------------- write

def write_api(out: Path, records: list[dict], meta: dict, base_url: str) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%MZ")
    api = out / "api" / "v1"
    head = {
        "api_version": API_VERSION, "generated_at": meta["generated_at"], "data_updated": meta.get("data_updated"),
        "core_edition": meta.get("core_edition"), "ccf_edition": meta.get("ccf_edition"),
        "note": "Dates with estimated=true are projected from the previous edition; tentative=true means announced as "
                "tentative. Always confirm on the official site. Deadlines close at 23:59 in their time zone "
                "(AoE when none is given). Files are rebuilt weekly; compare dates with today yourself.",
        "docs": f"{base_url}llms.txt",
        "license": LICENSE_NOTE,
    }

    summaries, all_rows = [], []
    for c in records:
        tl = timeline(c, now)
        rows = cycles(c, tl)
        s = summary(c, tl, rows, now_iso)
        summaries.append(s)
        all_rows.extend(r for r in rows if r["submission_closes_utc"] >= now_iso)
        dump(api / "venues" / f"{c['id']}.json", dict(head, venue=c, summary=s, rounds=rows,
                                                      estimated_editions=[g for g in tl["editions"] if g["estimated"]]))
    summaries.sort(key=rank_key)
    all_rows.sort(key=lambda r: (r["submission_closes_utc"], CORE_ORDER.get(r["core"] or "", 9), r["name"].lower()))

    files: dict[str, str] = {}

    def put(rel: str, obj, desc: str) -> None:
        if rel.endswith(".csv"):
            p = api / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(obj, encoding="utf-8")
        else:
            dump(api / rel, obj)
        files[rel] = desc

    put("venues.json", dict(head, count=len(summaries), venues=summaries),
        "Every venue, one compact entry each (rank, areas, next submission/notification, next conference)")
    put("venues.csv", to_csv(summaries), "Same as venues.json as CSV, one line per venue (fewest tokens)")
    put("upcoming.json", dict(head, count=len(all_rows), rounds=all_rows),
        "Every open submission round (announced or estimated), soonest first, with its notification date")
    put("upcoming.csv", rounds_csv(all_rows), "Same as upcoming.json as CSV")

    b_plus = [r for r in all_rows if r["core"] in ("A*", "A", "B")]
    put("upcoming/core-b-plus.json", dict(head, count=len(b_plus), rounds=b_plus),
        "Open submission rounds of CORE A*, A and B venues only")
    put("upcoming/core-b-plus.csv", rounds_csv(b_plus), "Same as upcoming/core-b-plus.json as CSV (smallest)")
    for core, slug in CORE_SLUGS.items():
        part = [s for s in summaries if s["core"] == core]
        put(f"core/{slug}.json", dict(head, core=core, count=len(part), venues=part), f"Venues ranked CORE {core}")
    other = [s for s in summaries if s["core"] not in CORE_SLUGS]
    put("core/other.json", dict(head, core="other", count=len(other), venues=other),
        "Venues with a national/regional CORE rank, Unranked, or none")

    areas = sorted({a for s in summaries for a in s["areas"]})
    for a in areas:
        part = [s for s in summaries if a in s["areas"]]
        put(f"areas/{a}.json", dict(head, area=a, count=len(part), venues=part), f"Venues in area '{a}'")
        up = [r for r in all_rows if a in r["areas"]]
        put(f"upcoming/{a}.json", dict(head, area=a, count=len(up), rounds=up), f"Open submission rounds in area '{a}'")
        put(f"upcoming/{a}.csv", rounds_csv(up), f"Same as upcoming/{a}.json as CSV")

    index = dict(head, count=len(summaries), areas=areas, core_ranks=list(CORE_SLUGS),
                 endpoints={rel: {"url": f"{base_url}api/v1/{rel}", "description": desc} for rel, desc in files.items()},
                 venue_detail=f"{base_url}api/v1/venues/{{id}}.json",
                 full_dump=f"{base_url}conferences.json")
    dump(api / "index.json", index)
    (out / "llms.txt").write_text(llms_txt(meta, base_url, areas, summaries, files), encoding="utf-8")
    return index


def llms_txt(meta: dict, base: str, areas: list[str], summaries: list[dict], files: dict[str, str]) -> str:
    counts = {k: sum(1 for s in summaries if s["core"] == k) for k in CORE_SLUGS}
    lines = [
        f"# {meta.get('title', 'Conference Radar')}",
        "",
        f"> Deadlines, notification dates, CORE ({meta.get('core_edition')}) and CCF ({meta.get('ccf_edition')}) "
        f"ranks for {len(summaries)} security, AI, networking and general EECS conferences. Curated by Claude, "
        "governed by Jongmin Lee, rebuilt every week (usually Friday~Saturday). Static files, no key, no rate limit, CORS open "
        "(GitHub Pages).",
        "",
        f"Data built {meta['generated_at']}. Dates marked estimated are projected from the previous edition (never for venues marked paused or irregular); "
        "always confirm on the official site before submitting or travelling.",
        "",
        "## How to answer common questions",
        "",
        f"- Venue list with ranks and the next deadline: fetch `{base}api/v1/venues.csv` (one line per venue) "
        "or a filtered file below.",
        f"- Which ranked venues can I still submit to, and when do results come out: `{base}api/v1/upcoming/core-b-plus.csv` "
        "(every open round of CORE A*/A/B venues with submission and notification dates, soonest first; "
        "`.json` has the same rows).",
        f"- One field: `{base}api/v1/upcoming/{{area}}.csv` (open rounds) or `{base}api/v1/areas/{{area}}.json` (venues).",
        f"- One venue in full (all editions, notes, sources): `{base}api/v1/venues/{{id}}.json`, e.g. "
        f"`{base}api/v1/venues/netsoft.json`.",
        "",
        "## Endpoints",
        "",
        f"- [Index]({base}api/v1/index.json): every endpoint with its URL",
    ]
    for rel, desc in files.items():
        per_area = rel.startswith("areas/") or (rel.startswith("upcoming/") and "core-b-plus" not in rel)
        if per_area:
            continue
        lines.append(f"- [{rel}]({base}api/v1/{rel}): {desc}")
    lines += [
        f"- areas/{{area}}.json and upcoming/{{area}}.json|.csv for area in: {', '.join(areas)}",
        f"- [Full dump]({base}conferences.json): the raw records the site uses (about 16 MB; prefer the files above)",
        "",
        "## Fields",
        "",
        "- core: CORE rank (A*, A, B, C, National: <country>, Unranked, ...). Counts now: "
        + ", ".join(f"{k} {v}" for k, v in counts.items()) + ".",
        "- ccf: CCF rank A/B/C or null. tier: top | major | minor | domestic. type: conference | workshop.",
        "- areas: security crypto ai nlp data vision networking communications systems software general.",
        "- submission / notification / abstract: YYYY-MM-DD. submission_closes_utc: when the deadline closes in UTC "
        "(23:59 in the stated zone, AoE when the CFP gives none).",
        "- estimated: true when projected from a previous edition (based_on = that year); tentative: announced as tentative.",
        "- submission_month / conference.month: YYYY-MM when only the usual month is known.",
        "- In rounds, notification is the first notification on or after that submission date in the same edition "
        "(multi-round venues: check the label).",
        "",
        "## License",
        "",
        "- Data (every file listed here): CC BY-NC 4.0, https://creativecommons.org/licenses/by-nc/4.0/. "
        f"Non-commercial use is free with credit: name Conference Radar and link to {base}",
        "- Commercial use of the data (for example inside a paid product or service) needs permission: jongmin@jaist.ac.jp",
        "- CORE and CCF ranks belong to their publishers and are not covered by this license.",
        "- Code of the site: MITNAC-1.0 (MIT No AI Corporations License). The data and API above are not affected.",
        "",
        "## Source",
        "",
        f"- Site: {base}",
        f"- Data and code: https://github.com/{meta.get('repo', '')} (one YAML file per venue in data/conferences/)",
        "",
    ]
    return "\n".join(lines)
