"""Rebuild the Winter basketball contests (winter.js) from the AD's Google Sheet.

Usage (from the repo root):
    python3 sync/build_site.py sync/winter26.raw.json [--dry-run]

Steps:
1. parse.py turns the raw Winter 26 sheet values into tagged events.
2. Basketball contests (games, scrimmages, tournaments) become site entries.
   Practices, tryouts and school items are skipped.
3. Writes winter.js, which index.html loads after its built-in data. winter.js swaps
   in these Winter basketball entries. Fall, Spring and cross country are untouched.
4. Prints a change summary. Exit code 0 = written or no change, 2 = safety brake.
"""
import json, re, sys, os
from datetime import date
sys.path.insert(0, os.path.dirname(__file__))
import parse as P

SITE = os.path.join(os.path.dirname(__file__), "..", "index.html")
BASKETBALL = {"Basketball", "Girls Basketball", "Boys Basketball"}
BRAKE = 0.25  # refuse to publish if Winter basketball count drops by more than 25%

def fmt_time(t):
    """'5:30pm' -> '5:30 PM', bare '5:00' -> '5:00 PM' (games are evenings)."""
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*([ap])?\.?m?\.?", t.strip(), re.I)
    if not m: return ""
    h, mi, ap = m.group(1), m.group(2) or "00", (m.group(3) or "").lower()
    if not ap: ap = "a" if 8 <= int(h) <= 11 and "am" in t.lower() else "p"
    return f"{int(h)}:{mi} {'AM' if ap == 'a' else 'PM'}"

TIME_TOKEN = re.compile(r"\(?\d{1,2}(?::\d{2})?\s*(?:am|pm)?\)?", re.I)

def all_times(t):
    out = []
    for m in re.finditer(r"(?<![#\d])(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))", t, re.I):
        out.append(fmt_time(m.group(1)))
    return out

def teams(t):
    """Return {'Boys': set(levels), 'Girls': set(levels)} for a basketball contest line."""
    s = t.lower()
    b, g = set(), set()
    if re.search(r"jv girls\s*&\s*boys", s): b.add("JV"); g.add("JV")
    if re.search(r"varsity girls\s*&\s*boys", s): b.add("Varsity"); g.add("Varsity")
    if re.search(r"\bjvb\b|jv boys", s): b.add("JV")
    if re.search(r"vg/vb", s): b.add("Varsity"); g.add("Varsity")
    if re.search(r"\bvbb\b|varsity boys", s): b.add("Varsity")
    if re.search(r"\bvg\b(?!/)", s): g.add("Varsity")
    if re.search(r"jv girls(?!\s*&)", s): g.add("JV")
    if not b and not g:
        if re.search(r"boys", s): b.add("Varsity")
        if re.search(r"girls|^gb", s): g.add("Varsity")
    return {"Boys": b, "Girls": g}

def level_label(levels):
    if levels == {"JV", "Varsity"}: return "JV & Varsity"
    return next(iter(levels))

def clean_opp(x):
    x = re.sub(r"\(.*?\)", "", x)
    x = re.sub(r"senior night|scrimmage", "", x, flags=re.I)
    x = TIME_TOKEN.sub(lambda m: "" if re.search(r"\d", m.group(0)) else m.group(0), x)
    x = re.sub(r"\b(GMC|GPA)\s*$", "", x.strip())
    return re.sub(r"\s+", " ", x).strip(" .,-")

def where(t):
    """Return (event, site, venue, kind_hint, note_hint) or None if unreadable."""
    s = re.sub(r"\s+", " ", t)
    # Tournament line: "A1 Hoops Tournament VG: vs Pickens (4:30pm @ JL Mann)"
    m = re.search(r"^(.*?tournament)\b.*?vs\.?\s+([^(]+)\((?:[^@)]*)@\s*([^)]+)\)", s, re.I)
    if m:
        return (f"vs {clean_opp(m.group(2))}", "Away", m.group(3).strip(), "Tournament", m.group(1).strip())
    # Neutral site: "@ Liberty vs. Green Upstate", "@ Laurens Shootout vs Ware Shoals"
    m = re.search(r"@\s*(.+?)\s+vs\.?\s+(.+)$", s, re.I)
    if m:
        place = clean_opp(m.group(1)); opp = clean_opp(m.group(2))
        note = place if re.search(r"shootout|tournament|classic", place, re.I) else ""
        venue = re.sub(r"\s*(shootout|tournament|classic)\b.*$", "", place, flags=re.I) or place
        return (f"vs {opp}", "Neutral", venue, "Tournament" if note else "", note)
    # Away tournament: "VBB @ Asheville Christmas Tournament Asheville High School"
    m = re.search(r"@\s*(.+?\btournament)\s*(.*)$", s, re.I)
    if m:
        return (m.group(1).strip(), "Away", clean_opp(m.group(2)) or clean_opp(m.group(1)), "Tournament", "")
    m = re.search(r"@\s*(.+)$", s)
    if m:
        opp = clean_opp(m.group(1))
        return (f"at {opp}", "Away", opp, "", "")
    m = re.search(r"\bvs\.?\s+(.+)$", s, re.I)
    if m:
        venue = "GPA" if re.search(r"\bGPA\b", m.group(1)) else "GMC"
        return (f"vs {clean_opp(m.group(1))}", "Home", venue, "", "")
    return None

HEADER = {2: "Doubleheader", 3: "Tripleheader", 4: "Four-game night"}

def contests(sheet_events):
    out, review = [], []
    for e in sheet_events:
        if e["sport"] not in BASKETBALL or e["type"] != "game":
            continue
        t = e["title"]
        w = where(t)
        tm = teams(t)
        if not w or not (tm["Boys"] or tm["Girls"]):
            review.append(f"{e['date']}: {t}")
            continue
        event, site, venue, kind_hint, note_hint = w
        kind = "Scrimmage" if re.search(r"scrimmage", t, re.I) else (kind_hint or "Game")
        times = all_times(t)
        time = " / ".join(dict.fromkeys(times)) if times else ""
        if len(times) == 2 and times[0].endswith("PM") and times[1].endswith("PM"):
            time = times[0][:-3] + " / " + times[1]
        games = len(tm["Boys"]) + len(tm["Girls"])
        senior = "Senior Night" if re.search(r"senior night", t, re.I) else ""
        for gender, other in (("Boys", "Girls"), ("Girls", "Boys")):
            lv = tm[gender]
            if not lv: continue
            notes = [n for n in (senior, note_hint) if n]
            if tm[other]:
                ol = level_label(tm[other])
                what = "JV and varsity games" if ol == "JV & Varsity" else f"{ol.replace('Varsity', 'varsity')} game"
                notes.append(f"{HEADER.get(games, 'Game night')} with the {other.lower()} {what}")
            # One entry per team (JV and Varsity split), so each can carry its own start time.
            for lvl in sorted(lv, key=lambda v: v != "JV"):
                t_lvl = time
                if len(lv) == 2 and len(times) == 2:
                    t_lvl = times[0] if lvl == "JV" else times[1]
                out.append({
                    "date": e["date"], "end": "", "sport": f"{gender} Basketball",
                    "team": lvl, "season": "Winter", "kind": kind,
                    "event": event, "site": site, "venue": venue, "time": t_lvl,
                    "note": ". ".join(notes), "emoji": "\U0001F3C0",
                })
    # Collapse consecutive days of the same tournament into one entry with an end date
    out.sort(key=lambda x: (x["sport"], x["team"], x["event"], x["date"]))
    merged = []
    for x in out:
        p = merged[-1] if merged else None
        if p and x["kind"] == "Tournament" and p["kind"] == "Tournament" and p["sport"] == x["sport"] and p["team"] == x["team"] \
           and p["event"] == x["event"] and p["venue"] == x["venue"] and \
           (date.fromisoformat(x["date"]) - date.fromisoformat(p["end"] or p["date"])).days <= 1:
            p["end"] = x["date"]
            continue
        merged.append(dict(x))
    from collections import Counter
    per_day = Counter((x["date"], x["sport"]) for x in merged)
    for x in merged:
        if per_day[(x["date"], x["sport"])] > 1:
            x["note"] = ". ".join(n for n in (f"{x['team']} game", x["note"]) if n)
        if x["end"]:
            a, b = date.fromisoformat(x["date"]), date.fromisoformat(x["end"])
            run = f"Runs {a.strftime('%b')} {a.day} to {b.day}" if a.month == b.month else f"Runs {a.strftime('%b')} {a.day} to {b.strftime('%b')} {b.day}"
            x["note"] = ". ".join(n for n in (x["note"], run) if n)
    return merged, review

def key(e):
    return (e["date"], e["sport"], e["team"], e["event"])

# ---- MaxPreps check -------------------------------------------------------
# sync/maxpreps.json holds the games read from MaxPreps, per team:
#   {"Boys Varsity": [{"date": "2026-12-09", "opponent": "Greenville Tech Charter",
#                      "site": "Home", "time": "8:00 PM"}, ...], "Girls Varsity": [...], "Boys JV": [...]}
# MaxPreps is the final authority on start times. Games found on only one side are reported.
# Teams missing from the file (e.g. Girls JV, which has no MaxPreps page) are not checked.
MAXPREPS = os.path.join(os.path.dirname(__file__), "maxpreps.json")
MISMATCHES = os.path.join(os.path.dirname(__file__), "mismatches.json")

def mp_time(t):
    t = (t or "").strip()
    return fmt_time(t) if re.search(r"\d", t) and not re.search(r"tba|tbd", t, re.I) else ""

def apply_maxpreps(entries, today):
    """Set MaxPreps start times on matching entries. Return (lines, mismatches)."""
    if not os.path.exists(MAXPREPS):
        return [], []
    mp = json.load(open(MAXPREPS, encoding="utf-8"))
    lines, mism = [], []
    for team_name, games in mp.items():
        gender, lvl = team_name.split()
        sport = f"{gender} Basketball"
        mine = [e for e in entries if e["sport"] == sport and e["team"] == lvl]
        def covers(e, d): return e["date"] <= d <= (e["end"] or e["date"])
        for g in games:
            hit = [e for e in mine if covers(e, g["date"])]
            if not hit:
                if g["date"] >= today:
                    mism.append(f"MaxPreps only: {g['date']} {team_name} {g['site']} {g['opponent']} {mp_time(g.get('time')) or 'time TBA'}")
                continue
            e = hit[0]
            t = mp_time(g.get("time"))
            if t and not e["end"] and e["time"] != t:
                lines.append(f"MAXPREPS TIME {e['date']} {team_name} {e['event']}: sheet '{e['time']}' -> MaxPreps '{t}'")
                e["time"] = t
        mp_dates = [g["date"] for g in games]
        for e in mine:
            if (e["end"] or e["date"]) >= today and not any(covers(e, d) for d in mp_dates):
                mism.append(f"Sheet only: {e['date']} {team_name} {e['event']} {e['time'] or 'no time'}")
    return lines, sorted(mism)

WINTER_JS = os.path.join(os.path.dirname(__file__), "..", "winter.js")
JS_HEAD = "/* Generated by sync/build_site.py from the AD's sheet (tab Winter 26). Do not hand-edit. */\n"
JS_MERGE = """(function () {
  var d = window.GMC_ATHLETICS;
  if (!d) return;
  d.events = d.events.filter(function (e) {
    return !(e.season === "Winter" && /Basketball$/.test(e.sport));
  }).concat(W.events).sort(function (a, b) {
    return a.date < b.date ? -1 : a.date > b.date ? 1 : a.sport < b.sport ? -1 : a.sport > b.sport ? 1 : 0;
  });
  d.events.forEach(function (e, i) { e.id = i + 1; });
  d.generated = W.generated;
})();
"""

def load_old():
    """Previous Winter basketball list: from winter.js if it exists, else from index.html."""
    if os.path.exists(WINTER_JS):
        s = open(WINTER_JS, encoding="utf-8").read()
        i = s.index("var W = ") + len("var W = ")
        j = s.index(";\n", i)
        return json.loads(s[i:j])["events"]
    html = open(SITE, encoding="utf-8").read()
    i = html.index("window.GMC_ATHLETICS =")
    j = html.index("};\n", i) + 1
    old = json.loads(html[i + len("window.GMC_ATHLETICS ="):j])["events"]
    return [{k: v for k, v in e.items() if k != "id"} for e in old
            if e["season"] == "Winter" and e["sport"] in ("Boys Basketball", "Girls Basketball")]

def main():
    raw = sys.argv[1]
    dry = "--dry-run" in sys.argv
    sheet = P.parse(json.load(open(raw)), date(2026, 11, 1), "Winter 26")
    new_w, review = contests(sheet)
    new_w.sort(key=lambda e: (e["date"], e["sport"], e["team"]))
    today = date.today().isoformat()
    mp_lines, mism = apply_maxpreps(new_w, today)
    for l in mp_lines: print(l)
    prev = json.load(open(MISMATCHES)) if os.path.exists(MISMATCHES) else []
    for m in mism: print("MISMATCH" + (" NEW" if m not in prev else "") + ":", m)
    for m in prev:
        d = re.search(r"\d{4}-\d{2}-\d{2}", m)
        if m not in mism and d and d.group(0) >= today: print("MISMATCH RESOLVED:", m)
    if not dry and mism != prev:
        open(MISMATCHES, "w", encoding="utf-8").write(json.dumps(mism, indent=1) + "\n")
    old_w = load_old()

    if old_w and len(new_w) < len(old_w) * (1 - BRAKE):
        print(f"SAFETY BRAKE: Winter basketball would drop from {len(old_w)} to {len(new_w)} entries. Nothing published.")
        sys.exit(2)

    old_map = {key(e): e for e in old_w}
    new_map = {key(e): e for e in new_w}
    added = [k for k in new_map if k not in old_map]
    removed = [k for k in old_map if k not in new_map]
    changed = [k for k in new_map if k in old_map and new_map[k] != old_map[k]]

    def label(k, m):
        e = m[k]
        return f"{e['date']} {e['sport']} {e['team']} {e['event']}" + (f" {e['time']}" if e.get("time") else "")
    for k in sorted(added): print("ADDED  ", label(k, new_map))
    for k in sorted(removed): print("REMOVED", label(k, old_map))
    for k in sorted(changed):
        diffs = [f"{f}: '{old_map[k].get(f,'')}' -> '{new_map[k][f]}'" for f in new_map[k] if new_map[k][f] != old_map[k].get(f)]
        print("CHANGED", label(k, new_map), "|", "; ".join(diffs))
    for r in review: print("REVIEW (could not read, left off the site):", r)

    if os.path.exists(WINTER_JS) and not (added or removed or changed):
        print("NO CHANGES")
        return
    payload = json.dumps({"generated": date.today().isoformat(), "events": new_w}, ensure_ascii=False, separators=(",", ":"))
    js = JS_HEAD + "var W = " + payload + ";\n" + JS_MERGE
    if dry:
        print(f"DRY RUN: would write winter.js with {len(new_w)} Winter basketball entries")
        return
    open(WINTER_JS, "w", encoding="utf-8").write(js)
    print(f"WROTE winter.js: {len(new_w)} Winter basketball entries")

if __name__ == "__main__":
    main()
