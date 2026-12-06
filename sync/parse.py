"""Parse the AD's wall-calendar tabs (Google Sheet values) into structured events.

Usage: python3 parse.py <raw_values.json> <first_sunday YYYY-MM-DD> <tab name> [keep_from] [keep_to]
Prints a JSON list of events to stdout.

Layout: columns A-G = Sun-Sat. A "date row" holds day numbers. Cells below it,
until the next date row, are events for that column's day.
"""
import json, re, sys
from datetime import date, timedelta

MONTH_PREFIX = re.compile(r"^(?:[A-Za-z]+\s+)?(\d{1,2})$")

def day_num(cell):
    m = MONTH_PREFIX.match(str(cell).strip())
    return int(m.group(1)) if m else None

def is_date_row(row):
    cells = [str(c).strip() for c in row if str(c).strip()]
    return len(cells) >= 2 and all(day_num(c) is not None for c in cells) and day_num(row[0]) is not None

def clean(text):
    return re.sub(r"\s+", " ", str(text)).strip()

# Stacked cells that continue the event above them, e.g. "Tournament" / "Asheville High School"
CONTINUATION = re.compile(r"^(tournament|[\w .'-]+ high school)$", re.I)

# Sport rules: first match wins. Order matters.
SPORT_RULES = [
    ("Basketball", r"girls\s*&\s*boys|\bjvb\b|vg/vb|bb picture"),
    ("Girls Basketball", r"^gb\b|\bgb:|girls\s*b-?ball|girls basketball|\bvg\b|jv girls"),
    ("Boys Basketball", r"boys\s*(b-?ball|ball)|\bvbb\b|\bbb\b|jv boys"),
    ("Volleyball", r"\bvb\b|volleyball"),
    ("Girls Golf", r"ggolf|girls golf"),
    ("Boys Golf", r"golf"),
    ("Cross Country", r"\bxc\b"),
    ("Girls Soccer", r"^gs\b"),
    ("Boys Soccer", r"^bs\b"),
    ("Track & Field", r"\btf\b|t&f|track|throwsfest"),
    ("Soccer", r"soccer"),
    ("Tennis", r"tennis"),
    ("Swim", r"swim"),
]

def classify_sport(t):
    for name, pat in SPORT_RULES:
        if re.search(pat, t, re.I):
            return name
    return "School"

def classify_type(t):
    s = t.lower()
    if "tryout" in s: return "tryout"
    if re.search(r"meeting", s): return "meeting"
    if re.search(r"media day|picture day|fundraiser|awards", s): return "other"
    if re.search(r"\bvs\.?\b|@|scrimmage|tournament|shootout|invitational|\bstate\b|qualifier|senior night|meet|county|region|fest|carnival|time trial|contest|alumni|challenge", s):
        if re.search(r"practice", s): return "practice"
        return "game"
    if re.search(r"practice|shoot around|strength|b-?ball|bball|distance track", s): return "practice"
    return "other"

TIME = re.compile(
    r"(?<![#\d])(\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?)"
    r"(?:\s*(?:-|to|/)\s*(\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?))?", re.I)

def extract_time(t):
    for m in TIME.finditer(t):
        a, b = m.group(1), m.group(2)
        if ":" in a or re.search(r"[ap]\.?m", a, re.I) or (b and (":" in b or re.search(r"[ap]\.?m", b, re.I))):
            return clean(m.group(0))
    return ""

def home_away(t, typ):
    if typ != "game": return ""
    if "@" in t: return "away"
    if re.search(r"\bvs\.?\b", t, re.I): return "home"
    return ""

def level(t):
    s = t.lower()
    v = bool(re.search(r"varsity|\bvg\b|vbb|/vb\b|\bv &|& v\b", s))
    jv = bool(re.search(r"\bjv", s))
    return {"jv": jv, "v": v}

def parse(rows, first_sunday, tab):
    events, sunday, week_cells = [], None, None
    week_index = -1
    for r_i, row in enumerate(rows):
        if is_date_row(row):
            week_index += 1
            sunday = first_sunday + timedelta(days=7 * week_index)
            a = day_num(row[0])
            if a != sunday.day:
                raise SystemExit(f"{tab}: date drift at sheet row {r_i+1}: column A says {a}, expected {sunday.isoformat()}")
            week_cells = {c: [] for c in range(7)}
            continue
        if sunday is None:
            continue
        for c in range(min(7, len(row))):
            text = clean(row[c])
            if not text or day_num(text) is not None and len(text) <= 2:
                continue
            if CONTINUATION.match(text) and week_cells[c]:
                week_cells[c][-1]["title"] += " " + text
                continue
            if re.fullmatch(r"[A-Za-z]+", text) and text.capitalize() in MONTHS:
                continue
            ev = {"date": (sunday + timedelta(days=c)).isoformat(), "title": text, "tab": tab}
            week_cells[c].append(ev)
            events.append(ev)
    for ev in events:
        t = ev["title"]
        ev["sport"] = classify_sport(t)
        ev["type"] = classify_type(t)
        ev["homeAway"] = home_away(t, ev["type"])
        ev["time"] = extract_time(t)
        ev.update(level(t))
    return events

MONTHS = {"January","February","March","April","May","June","July","August","September","October","November","December"}

if __name__ == "__main__":
    raw, start, tab = sys.argv[1], date.fromisoformat(sys.argv[2]), sys.argv[3]
    keep_from = sys.argv[4] if len(sys.argv) > 4 else "0000"
    keep_to = sys.argv[5] if len(sys.argv) > 5 else "9999"
    evs = parse(json.load(open(raw)), start, tab)
    seen, out = set(), []
    for e in evs:
        k = (e["date"], e["title"].lower())
        if e["sport"] != "School" and keep_from <= e["date"] <= keep_to and k not in seen:
            seen.add(k); out.append(e)
    out.sort(key=lambda e: (e["date"], e["sport"], e["title"]))
    json.dump(out, sys.stdout, indent=1)
