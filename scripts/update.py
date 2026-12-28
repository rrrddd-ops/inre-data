#!/usr/bin/env python3
"""Daily refresh of the InRe public feeds. Standard library only.

Writes:
  volunteering.json  - open volunteering calls for students
  youth-feed.json    - new conferences, exchanges, MUNs and camps + Eurodesk programme catalogue
  events.json        - drops summits that are already over
Only titles, short summaries and links to the original pages are stored.
"""
import datetime as dt, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (compatible; InReFeedBot/1.0; +https://github.com/rrrddd-ops/inre-data)"
TODAY = dt.datetime.now(dt.timezone.utc).date()
FRESH_DAYS = 60          # undated calls are kept this long after publication
PER_PAGE = 30

# (source name, site, {category id: kind})
# a category id, or a search word (then only posts with "volunteer" in the title are kept)
VOLUNTEER = [
    ("Opportunity Desk", "https://opportunitydesk.org", {105: "volunteer", "volunteer": "volunteer"}),
    ("Opportunities for Youth", "https://opportunitiesforyouth.org", {1572: "volunteer", "volunteer": "volunteer"}),
    ("OYA Opportunities", "https://oyaop.com", {"volunteer": "volunteer", "volunteering": "volunteer"}),
]
YOUTH = [
    ("OYA Opportunities", "https://oyaop.com", {3: "conference", 6: "exchange", 10: "mun", 14: "school"}),
    ("Opportunity Desk", "https://opportunitydesk.org", {10: "conference"}),
    ("Opportunities for Youth", "https://opportunitiesforyouth.org", {1568: "conference"}),
]
EURODESK = "https://programmes.eurodesk.eu/rss"

MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
MRE = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RES = [
    re.compile(r"\b(?P<m>%s)\.?\s*(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s*(?P<y>20\d\d)\b" % MRE, re.I),
    re.compile(r"\b(?P<d>\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(?P<m>%s)\.?,?\s*(?P<y>20\d\d)\b" % MRE, re.I),
]
AGE_RES = [
    re.compile(r"\b(?:aged?|ages|age limit|age range|age)\s*(?:of|between|from|:)?\s*(\d{2})\s*(?:–|—|-|to|and)\s*(\d{2})\b", re.I),
    re.compile(r"\bbetween\s+(?:the\s+ages\s+of\s+)?(\d{2})\s*(?:and|–|-|to)\s*(\d{2})\s*(?:years|year)", re.I),
    re.compile(r"\b(\d{2})\s*(?:–|—|-|to)\s*(\d{2})\s*(?:years|year|yrs|y\.o)", re.I),
]
MINAGE_RE = re.compile(r"\b(?:minimum age|at least|aged?)\s*(?:of\s+)?(\d{2})\s*(?:years old|years of age|or older|or above|and above|\+)", re.I)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/rss+xml, */*"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
            time.sleep(1.5)                      # stay polite to the source sites
            return data
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or attempt == 3:
                raise
            time.sleep(8 * (attempt + 1))


def clean(s):
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s.replace("\u200b", "")).strip()


def parse_date(text):
    best = None
    for rx in DATE_RES:
        for m in rx.finditer(text):
            try:
                d = dt.date(int(m["y"]), MONTHS[m["m"].lower()], int(m["d"]))
            except (ValueError, KeyError):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), d)
    return best[1] if best else None


def deadline(title, body):
    """Latest date mentioned right after the word 'deadline' (rolling/early-bird safe)."""
    found = []
    for src in (title, body):
        for m in re.finditer(r"deadline", src, re.I):
            d = parse_date(src[m.end():m.end() + 90])
            if d:
                found.append(d)
    return max(found) if found else None


def ages(text):
    for rx in AGE_RES:
        m = rx.search(text)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 10 <= a < b <= 45:
                return [a, b]
    m = MINAGE_RE.search(text)
    if m and 12 <= int(m.group(1)) <= 30:
        return [int(m.group(1)), None]
    return None


def summary(excerpt, title):
    s = clean(excerpt)
    s = re.sub(r"^\s*Deadline:\s*[^.]{0,40}?20\d\d\s*", "", s, flags=re.I)
    if s.lower().startswith(title.lower()):
        s = s[len(title):].lstrip(" .:–-")
    s = re.sub(r"\s*(\[…\]|\[\.\.\.\]|…|Read more.*)$", "", s).strip()
    if len(s) > 220:
        s = s[:220].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return s


def wp(name, site, cats):
    out = []
    for cat, kind in cats.items():
        key = "categories" if isinstance(cat, int) else "search"
        q = urllib.parse.urlencode({key: cat, "per_page": PER_PAGE, "orderby": "date",
                                    "_fields": "id,date,link,title,excerpt,content"})
        posts = json.loads(get(f"{site}/wp-json/wp/v2/posts?{q}"))
        for p in posts:
            title = clean(p["title"]["rendered"])
            body = clean(p["content"]["rendered"])
            link = p["link"]
            if not title or not link.startswith("https://"):
                continue
            if key == "search" and not re.search(r"volunt", title, re.I):
                continue
            pub = dt.date.fromisoformat(p["date"][:10])
            dl = deadline(title, body)
            if dl and dl < TODAY:
                continue
            if not dl and (TODAY - pub).days > FRESH_DAYS:
                continue
            both = title + " " + body
            out.append({
                "id": re.sub(r"\W+", "", urllib.parse.urlparse(site).netloc.split(".")[0]) + "-" + str(p["id"]),
                "title": title[:200], "url": link, "source": name, "kind": kind,
                "published": pub.isoformat(), "deadline": dl.isoformat() if dl else None,
                "age": ages(body),
                "funded": bool(re.search(r"fully[- ]funded", both, re.I)),
                "online": bool(re.search(r"\b(online|virtual|remote)\b", title, re.I)),
                "summary": summary(p["excerpt"]["rendered"], title),
            })
    return out


def collect(sources, errors):
    items, seen = [], set()
    for name, site, cats in sources:
        try:
            got = wp(name, site, cats)
        except Exception as e:  # one broken source must not stop the others
            errors.append(f"{name}: {type(e).__name__}: {e}")
            continue
        for it in got:
            key = re.sub(r"\W+", "", it["title"].lower())[:60]
            # Same call reposted by another site: same first words and same deadline.
            t = re.sub(r"\([^)]*\)", " ", it["title"].lower())
            t = re.sub(r"^\W*(call for (applications|participants|proposals)|apply now|applications? (are )?open( for)?)\W*", "", t)
            topic = " ".join(re.findall(r"[a-z]{3,}", t)[:3]) + "|" + (it["deadline"] or "")
            if it["id"] in seen or key in seen or (it["deadline"] and topic in seen):
                continue
            seen.update((it["id"], key, topic))
            items.append(it)
    items.sort(key=lambda i: (i["deadline"] or "9999", i["published"]), reverse=False)
    dated = [i for i in items if i["deadline"]]
    undated = sorted((i for i in items if not i["deadline"]), key=lambda i: i["published"], reverse=True)
    return dated + undated


def eurodesk(errors):
    try:
        root = ET.fromstring(get(EURODESK))
    except Exception as e:
        errors.append(f"Eurodesk: {type(e).__name__}: {e}")
        return None
    out = []
    for it in root.iter("item"):
        t, g, d = (clean(it.findtext(k) or "") for k in ("title", "guid", "description"))
        if t and g.startswith("https://programmes.eurodesk.eu/"):
            out.append({"title": t[:200], "url": g, "summary": d[:260]})
    out.sort(key=lambda i: i["title"].lower())
    return out or None


def load(name):
    try:
        return json.load(open(os.path.join(ROOT, name), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(name, data):
    """Rewrite only when the content (not the timestamp) changed."""
    old = load(name)
    strip = lambda d: {k: v for k, v in (d or {}).items() if k != "updated"}
    if old is not None and strip(old) == strip(data):
        return False
    with open(os.path.join(ROOT, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return True


def main():
    errors, changed = [], []
    stamp = TODAY.isoformat()

    vol = collect(VOLUNTEER, errors)
    old = load("volunteering.json") or {}
    if len(vol) >= 3 or not old.get("items"):           # never wipe a good list on a bad day
        if save("volunteering.json", {"updated": stamp, "items": vol}):
            changed.append("volunteering.json")

    feed = collect(YOUTH, errors)
    old = load("youth-feed.json") or {}
    progs = eurodesk(errors) or old.get("programmes") or []
    if len(feed) < 5 and old.get("items"):
        feed = old["items"]
    if save("youth-feed.json", {"updated": stamp, "items": feed, "programmes": progs}):
        changed.append("youth-feed.json")

    ev = load("events.json")
    if ev and isinstance(ev.get("events"), list):
        keep = [e for e in ev["events"] if not e.get("end") or e["end"] >= stamp]
        if keep and len(keep) != len(ev["events"]):
            ev["events"], ev["updated"] = keep, stamp
            save("events.json", ev)
            changed.append("events.json")

    print("changed:", ", ".join(changed) or "nothing")
    print(f"volunteering {len(vol)} · youth feed {len(feed)} · programmes {len(progs)}")
    for e in errors:
        print("warning:", e, file=sys.stderr)
    if len(errors) >= len(VOLUNTEER) + len(YOUTH):
        sys.exit("all sources failed")


if __name__ == "__main__":
    main()
