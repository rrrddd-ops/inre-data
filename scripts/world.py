#!/usr/bin/env python3
"""World events digest for the InRe app -> world.json

Sources (text licensed CC BY-SA 4.0, abridged):
  ru: https://ru.wikipedia.org/wiki/Шаблон:Текущие_события_на_заглавной_странице
  en: https://en.wikipedia.org/wiki/Template:In_the_news
      https://en.wikipedia.org/wiki/Portal:Current_events
The file is only rewritten when the content changes.
"""
import datetime, json, re, sys, time, urllib.parse, urllib.request

UA = "InReFeedBot/1.0 (https://github.com/rrrddd-ops/inre-data)"
OUT = "world.json"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
CATS = {"Armed conflicts and attacks": "conflict", "International relations": "ir",
        "Politics and elections": "politics", "Business and economy": "economy",
        "Law and crime": "law", "Disasters and accidents": "disaster",
        "Health and environment": "health", "Science and technology": "science",
        "Arts and culture": "culture", "Sports": "sport"}
KEEP = ["conflict", "ir", "politics", "economy", "law", "health", "disaster", "science"]
LIMIT = {"conflict": 8, "ir": 5, "politics": 5, "economy": 4, "law": 2, "health": 2, "disaster": 2, "science": 2}


def wikitext(lang, page):
    q = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "wikitext",
                                "format": "json", "formatversion": 2, "redirects": 1})
    req = urllib.request.Request(f"https://{lang}.wikipedia.org/w/api.php?{q}", headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.load(r)["parse"]["wikitext"]
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(2 + attempt * 3)
    raise err


def page_url(lang, title):
    title = title.split("#")[0].strip().replace(" ", "_")
    return f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(title, safe="_(),:!'")


def strip_templates(s):
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\{\{(?:nowrap|avoid wrap|nobr)\|([^{}]*)\}\}", r"\1", s, flags=re.I)
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    return s


def plain(s):
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", s, flags=re.S)
    s = strip_templates(s)
    s = re.sub(r"\[\[(?:File|Файл|Image|Изображение):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ")
    s = re.sub(r"\(\s*(?:pictured|на фото|на илл\.)[^)]*\)", "", s, flags=re.I)
    s = re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", s)).strip()
    return s


def bold_link(raw):
    m = re.search(r"'''+\s*(?:'')?\[\[([^\]|]+)", raw) or re.search(r"\[\[([^\]|]+)", raw)
    return m.group(1) if m else None


def headlines(lang, page):
    w = wikitext(lang, page)
    w = re.sub(r"<noinclude>.*?</noinclude>", "", w, flags=re.S)
    out, topics, mode = [], [], None
    for line in w.splitlines():
        line = line.rstrip()
        if re.match(r"[;|]\s*(Актуальные темы|currentevents)", line.strip(" {|")) or "currentevents" in line[:20]:
            mode = "topics"; continue
        if re.match(r"\|\s*recentdeaths|.*Недавно умершие", line):
            mode = "skip"; continue
        if line.startswith("}}"):
            mode = None; continue
        if mode == "topics" and re.match(r"[:*]\s*(?:<!--.*?-->)?\s*\[\[", line):
            t, title = plain(line.lstrip(":* ")), bold_link(line)
            if t and title and len(topics) < 6:
                t = re.sub(r"\s*\(\s*\)", "", t)
                topics.append({"t": t[:1].upper() + t[1:], "u": page_url(lang, title)})
            continue
        if mode is None and line.startswith("*") and not line.startswith("**"):
            m = re.match(r"\*\s*<!--\s*([A-Za-z]{3}) (\d{1,2})\s*-->", line)
            t, title = plain(line.lstrip("* ")), bold_link(line)
            if not t or not title or len(t) < 20:
                continue
            it = {"t": t[:400], "u": page_url(lang, title)}
            if m:
                it["on"] = f"{m.group(1)} {int(m.group(2))}"
            out.append(it)
    return out[:8], topics


def day_log(day):
    page = f"Portal:Current events/{day.year} {MONTHS[day.month - 1]} {day.day}"
    try:
        w = wikitext("en", page)
    except Exception:  # noqa: BLE001
        return []
    items, cat, chain = [], None, {}
    for line in w.splitlines():
        m = re.match(r"'''(.+?)'''\s*$", line.strip())
        if m:
            cat = CATS.get(m.group(1).strip()); chain = {}; continue
        m = re.match(r"(\*+)\s*(.*)", line)
        if not m or not cat:
            continue
        depth, body = len(m.group(1)), m.group(2)
        srcs = re.findall(r"\[(https?://[^\s\]]+)\s+\(([^\]]*?)\)\]", body)
        if not srcs:
            chain = {k: v for k, v in chain.items() if k < depth}
            chain[depth] = plain(body)
            continue
        text = plain(re.sub(r"\[https?://[^\]]*\]", "", body))
        if len(text) < 30:
            continue
        url, name = srcs[0]
        topic = [chain[k] for k in sorted(chain) if k < depth and chain[k]]
        it = {"c": cat, "t": text[:420], "u": url, "s": plain(name)[:40] or "source", "d": day.isoformat()}
        if topic:
            it["k"] = topic[-1][:80]
        if url.startswith("https://"):
            items.append(it)
    return items


def main():
    today = datetime.datetime.now(datetime.timezone.utc).date()
    ru, ru_topics = headlines("ru", "Шаблон:Актуальные события")
    en, en_topics = headlines("en", "Template:In the news")
    log = []
    for back in range(0, 4):
        for it in day_log(today - datetime.timedelta(days=back)):
            log.append(it)
        if len({i["d"] for i in log}) >= 2 and len(log) >= 12:
            break
    picked, count = [], {}
    for it in sorted(log, key=lambda i: (-int(i["d"].replace("-", "")), KEEP.index(i["c"]) if i["c"] in KEEP else 99)):
        c = it["c"]
        if c not in KEEP or count.get((it["d"], c), 0) >= LIMIT[c]:
            continue
        count[(it["d"], c)] = count.get((it["d"], c), 0) + 1
        picked.append(it)
    picked = picked[:30]
    if len(ru) < 2 or len(en) < 2:
        print("too few headlines, keeping the old file", len(ru), len(en)); return 0
    body = {"ru": {"items": ru, "topics": ru_topics, "src": "https://ru.wikipedia.org/wiki/Заглавная_страница"},
            "en": {"items": en, "topics": en_topics, "src": "https://en.wikipedia.org/wiki/Portal:Current_events"},
            "log": picked, "license": "CC BY-SA 4.0 (Wikipedia), abridged"}
    try:
        old = json.load(open(OUT, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    if {k: old.get(k) for k in body} == body:
        print("no changes"); return 0
    data = {"updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **body}
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("world.json:", len(ru), "ru,", len(en), "en,", len(picked), "log items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
