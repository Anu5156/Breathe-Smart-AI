"""Weather and air-quality news from India's well-known newspapers, with a short AI note on every story.

Where the stories come from (all free, no keys):
  1. Google News RSS, searched once per newspaper (site:thehindu.com, site:timesofindia.indiatimes.com, ...)
     plus one search for the user's city and one for their state.
  2. The newspapers' own RSS feeds, filtered to air-pollution stories.
Everything is fetched in parallel with short timeouts, de-duplicated, ranked (local + newest first)
and then summarised by the LLM in one call: an overall brief plus a one-line note per story.
"""

import html
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from .. import db
from . import llm

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BreatheSmartAI/1.0"}

# Well-known newspapers: display name -> domain
PAPERS = {
    "The Hindu": "thehindu.com",
    "The Times of India": "timesofindia.indiatimes.com",
    "Hindustan Times": "hindustantimes.com",
    "The Indian Express": "indianexpress.com",
    "NDTV": "ndtv.com",
    "Deccan Herald": "deccanherald.com",
    "The Economic Times": "economictimes.indiatimes.com",
    "India Today": "indiatoday.in",
    "Down To Earth": "downtoearth.org.in",
    "Mint": "livemint.com",
    "The New Indian Express": "newindianexpress.com",
    "Business Standard": "business-standard.com",
}

# Other well-known outlets: recognised as trusted when they turn up, but not searched one by one
MORE_KNOWN = {
    "The Week": "theweek.in",
    "Outlook": "outlookindia.com",
    "The Tribune": "tribuneindia.com",
    "Deccan Chronicle": "deccanchronicle.com",
    "News18": "news18.com",
    "Firstpost": "firstpost.com",
    "Times Now": "timesnownews.com",
    "ANI": "aninews.in",
    "The Statesman": "thestatesman.com",
    "Free Press Journal": "freepressjournal.in",
    "Moneycontrol": "moneycontrol.com",
    "Scroll": "scroll.in",
    "The Quint": "thequint.com",
    "Zee News": "zeenews.india.com",
    "Hindustan Times Tech": "ht.com",
    "The Federal": "thefederal.com",
    "South First": "thesouthfirst.com",
    "Bangalore Mirror": "bangaloremirror.indiatimes.com",
}

# The papers' own feeds (best effort: any feed that fails is skipped)
FEEDS = {
    "The Hindu": "https://www.thehindu.com/news/national/feeder/default.rss",
    "The Times of India": "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms",
    "Hindustan Times": "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml",
    "The Indian Express": "https://indianexpress.com/section/india/feed/",
    "NDTV": "https://feeds.feedburner.com/ndtvnews-india-news",
    "India Today": "https://www.indiatoday.in/rss/1206514",
    "Deccan Herald": "https://www.deccanherald.com/rss/india.rss",
}

# A story must be about the weather or the air to be shown. Checked on the HEADLINE, not just the blurb.
TOPIC = re.compile(
    r"\b(weather|imd|met department|forecast|rain|rains|rainfall|drizzle|downpour|showers?|monsoon|cyclone|"
    r"depression|storm|thunder\w*|lightning|hail\w*|cloudburst|flood\w*|waterlogg\w*|fog\w*|mist|haze|hazy|"
    r"smog\w*|cold wave|cold day|chill\w*|frost|winter|heatwave|heat wave|heat|hot|temperature|mercury|celsius|"
    r"°c|humid\w*|wind\w*|snow\w*|air quality|aqi|air pollution|pollution|pm ?2\.5|pm ?10|"
    r"grap|stubble|visibility|climate|yellow alert|orange alert|red alert)\b",
    re.I,
)
# Headlines that mention a weather word but are about something else
OFF_TOPIC = re.compile(
    r"\b(cricket|ipl|t20|odi|test match|match|football|hockey|kabaddi|sensex|nifty|stock|shares?|ipo|market cap|"
    r"election|poll(s|ing)? (date|result)|bjp|congress|minister quits|box office|film|movie|trailer|actor|actress|"
    r"bollywood|ott|song|album|gold price|petrol price|recipe|horoscope|hot seat|hot take|heated debate|heats up|"
    r"storm(s|ed)? (into|out)|brainstorm|weathers? the|under the weather|political storm|winter session|"
    r"investment climate|business climate|political climate|heated|flood of|rain of|reign|rainbow)\b",
    re.I,
)
QUERY = (
    '(weather OR rain OR fog OR smog OR "cold wave" OR temperature OR IMD OR cyclone OR "air quality" '
    'OR AQI OR "heavy rain" OR thunderstorm)'
)


def relevant(title: str) -> bool:
    """True when a headline is about weather or air quality."""
    return bool(TOPIC.search(title)) and not OFF_TOPIC.search(title)


_cache: dict = {}
CACHE_SECONDS = 30 * 60


def _rss(url: str, timeout: float = 8) -> list[dict]:
    r = httpx.get(url, headers=UA, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for it in root.iter("item"):
        src = it.find("source")
        out.append(
            {
                "title": html.unescape((it.findtext("title") or "").strip()),
                "link": (it.findtext("link") or "").strip(),
                "date": it.findtext("pubDate") or "",
                "desc": _plain(it.findtext("description") or ""),
                "source": (src.text or "").strip() if src is not None and src.text else "",
                "source_url": src.get("url", "") if src is not None else "",
            }
        )
    return out


def _bing(q: str) -> list[dict]:
    """Bing News RSS: a second news aggregator, used in case Google News is slow or blocked on the network."""
    from urllib.parse import parse_qs, urlparse

    r = httpx.get(
        "https://www.bing.com/news/search",
        params={"q": q, "format": "rss", "cc": "IN", "setlang": "en-IN"},
        headers=UA,
        timeout=8,
        follow_redirects=True,
    )
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        real = parse_qs(urlparse(link).query).get("url", [link])[0]
        src = next((c.text for c in it if c.tag.endswith("Source") and c.text), "")
        out.append(
            {
                "title": html.unescape((it.findtext("title") or "").strip()),
                "link": real,
                "date": it.findtext("pubDate") or "",
                "desc": _plain(it.findtext("description") or ""),
                "source": src.strip(),
                "source_url": real,
            }
        )
    return out


def _plain(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", html.unescape(s))
    return re.sub(r"\s+", " ", s).strip()


def _google(q: str) -> list[dict]:
    url = "https://news.google.com/rss/search"
    params = {"q": f"{q} when:7d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"}
    return _rss(str(httpx.URL(url, params=params)))


def _when(d: str) -> datetime:
    try:
        t = parsedate_to_datetime(d)
        return t if t.tzinfo else t.replace(tzinfo=UTC)
    except Exception:
        return datetime(1970, 1, 1, tzinfo=UTC)


def _paper_of(item: dict) -> str | None:
    """Name the newspaper from the feed's <source> tag or the link's domain."""
    hay = f"{item.get('source_url', '')} {item.get('link', '')}".lower()
    for name, dom in sorted((PAPERS | MORE_KNOWN).items(), key=lambda kv: -len(kv[1])):
        if dom in hay:
            return name
    s = item.get("source", "")
    for name in PAPERS | MORE_KNOWN:
        if s and (s.lower() in name.lower() or name.lower() in s.lower()):
            return name
    return s or None


def _clean_title(t: str, paper: str | None) -> str:
    # Google News titles end with " - The Hindu"; strip that tail, but leave other dashes alone
    m = re.match(r"^(.*\S)\s+-\s+([^-]{2,60})$", t)
    if m and (len(m.group(2).split()) <= 6):
        return m.group(1).strip()
    return t.strip()


_COORDS = re.compile(r"^\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*$")


def place() -> tuple:
    """City and state names for the saved location (never raw coordinates)."""
    loc = db.location()
    p = loc.get("place") or {}
    city, state = p.get("city"), p.get("state")
    label = loc.get("city") or ""
    if not city:
        if label and not _COORDS.match(label) and "not detected" not in label:
            parts = [x.strip() for x in label.split(",") if x.strip()]
            city = parts[-1] if len(parts) > 1 and p.get("area") else parts[0]
            state = state or (parts[1] if len(parts) > 1 else None)
        else:
            from .routes import reverse_geocode

            got = reverse_geocode(loc["lat"], loc["lon"])
            if got and (got.get("city") or got.get("state")):
                city, state = got.get("city"), got.get("state")
                db.set_setting("location", {**loc, "city": got.get("label") or city or state, "place": got})
    return city, state


def collect(city: str, state: None) -> tuple:
    """Fetch headlines from all papers and feeds in parallel."""
    jobs = {}
    with ThreadPoolExecutor(24) as ex:
        if city:
            jobs[ex.submit(_google, f'"{city}" {QUERY}')] = "local"
        if state and state != city:
            jobs[ex.submit(_google, f'"{state}" {QUERY}')] = "state"
        jobs[ex.submit(_google, f"India {QUERY}")] = "national"
        # second aggregator with plain wording, in case Google News is blocked on this network
        town = re.sub(r"\s+taluk$", "", city or "", flags=re.I)
        for q, kind in (
            (f"{town} weather", "local"),
            (f"{state} weather rain", "state"),
            (f"{town} air quality AQI", "local"),
            ("IMD weather forecast India", "national"),
            ("India air quality AQI smog", "national"),
        ):
            if q.split()[0] not in ("None", ""):
                jobs[ex.submit(_bing, q)] = kind
        for dom in PAPERS.values():
            jobs[ex.submit(_google, f"{QUERY} site:{dom}")] = "paper"
        for name, url in FEEDS.items():
            jobs[ex.submit(_rss, url)] = f"feed:{name}"
        found, ok = [], 0
        for fut, kind in jobs.items():
            try:
                rows = fut.result(timeout=15)
                ok += 1
            except Exception:
                continue
            for r in rows:
                if not relevant(_clean_title(r["title"], None)):
                    continue  # weather and air only
                if kind.startswith("feed:"):
                    r["source"] = kind[5:]
                r["kind"] = kind
                found.append(r)
    return found, ok, len(jobs)


def rank(rows: list, city: str, state: str | None, limit: int = 14) -> list:
    """Keep relevant, recent, de-duplicated stories, local first."""
    seen, out = set(), []
    for r in rows:
        paper = _paper_of(r)
        title = _clean_title(r["title"], paper)
        key = re.sub(r"[^a-z0-9]", "", title.lower())[:70]
        if not title or key in seen:
            continue
        seen.add(key)
        text = f"{title} {r.get('desc', '')}".lower()
        local = bool(city and city.lower() in text)
        regional = bool(state and state.lower() in text)
        out.append(
            {
                "title": title,
                "paper": paper or "News",
                "known": paper in PAPERS or paper in MORE_KNOWN,
                "link": r["link"],
                "date": r["date"],
                "when": _when(r["date"]),
                "desc": r.get("desc", "")[:400],
                "scope": "local" if local else "state" if regional else "india",
            }
        )
    # well-known papers first, then local > state > national, newest first
    order = {"local": 0, "state": 1, "india": 2}
    out.sort(key=lambda x: (not x["known"], order[x["scope"]], -x["when"].timestamp()))
    known = [x for x in out if x["known"]]
    picked = known[:limit] if len(known) >= 6 else out[:limit]
    # keep variety: no paper takes more than 3 slots
    per, final = {}, []
    for x in picked:
        if per.get(x["paper"], 0) < 3:
            final.append(x)
            per[x["paper"]] = per.get(x["paper"], 0) + 1
    final.sort(key=lambda x: (order[x["scope"]], -x["when"].timestamp()))
    return final


def _offline_note(x: dict) -> str:
    d = x["desc"]
    if d and d.lower()[:40] != x["title"].lower()[:40]:
        words = d.split()
        return " ".join(words[:28]) + ("…" if len(words) > 28 else "")
    return ""


def summarise(items: list, city: str, lang: str = "English") -> tuple:
    """One LLM call: relevance check + overall brief + a one-line note per story. Falls back to the papers' blurbs."""
    if not items or not llm.available():
        return None, None, None
    lines = "\n".join(
        f"{i + 1}. [{x['paper']}] {x['title']}" + (f" — {x['desc'][:160]}" if x["desc"] else "")
        for i, x in enumerate(items)
    )
    prompt = (
        f"You are the weather and air-quality desk of a family assistant for {city or 'India'}. "
        f"Here are recent newspaper stories:\n{lines}\n\n"
        'Return JSON: {"relevant": [one true/false per story, same order: true ONLY if the story is mainly about '
        "weather (rain, fog, cold, heat, storms, IMD forecasts and alerts) or air quality/smog; false for politics, "
        "sport, business, crime or entertainment even if a weather word appears], "
        '"summary": [3 to 4 short bullet strings about the weather and air only: what is happening, any IMD or '
        "pollution-board alert, and what families should do], "
        '"notes": [one string per story, same order, max 22 words, plain facts from the headline only, '
        "no speculation]}. "
        f"Write in {lang}."
    )
    try:
        j = llm.generate(prompt, temperature=0.2, json_mode=True)
        notes = j.get("notes") if isinstance(j, dict) else None
        summ = j.get("summary") if isinstance(j, dict) else None
        keep = j.get("relevant") if isinstance(j, dict) else None
        if isinstance(summ, list):
            summ = "\n".join(f"- {s}" for s in summ if s)
        return summ, notes if isinstance(notes, list) else None, keep if isinstance(keep, list) else None
    except llm.LLMUnavailable:
        return None, None, None
    except Exception:
        return None, None, None


def clear_cache() -> None:
    """Forget cached news so the next request fetches fresh stories."""
    _cache.clear()


def news(lang: str = "English") -> dict:
    """Weather and air news for the user's place, with short notes (cached 30 minutes)."""
    city, state = place()
    key = (city, state, lang)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    rows, ok, total = collect(city, state)
    items = rank(rows, city, state)
    summ, notes, keep = summarise(items, city, lang)
    for i, x in enumerate(items):
        note = notes[i] if notes and i < len(notes) and isinstance(notes[i], str) else ""
        x["note"] = note.strip() or _offline_note(x)
        x["keep"] = not (keep and i < len(keep) and keep[i] is False)  # the AI's second relevance check
    items = [x for x in items if x.pop("keep")]
    for x in items:
        x["date"] = x["when"].astimezone().strftime("%d %b, %I:%M %p") if x["when"].year > 1970 else ""
        x.pop("when")
        x.pop("desc")
    if not items:
        return {  # not cached, so the next visit tries again
            "place": city or state or "India",
            "items": [],
            "papers": [],
            "mode": "offline",
            "summary": "Could not load newspaper stories right now. "
            + ("Check the internet connection." if ok == 0 else "No weather or air-quality stories found this week."),
            "reached": ok,
            "tried": total,
        }
    papers = sorted({x["paper"] for x in items})
    res = {
        "place": city or state or "India",
        "items": items,
        "papers": papers,
        "reached": ok,
        "tried": total,
        "summary": summ
        or f"{len(items)} recent weather and air-quality stories from {', '.join(papers[:5])}"
        f"{' and more' if len(papers) > 5 else ''}. Tap a story to read it in full.",
        "mode": llm.last_provider() if summ else "offline",
        "updated": datetime.now().strftime("%I:%M %p"),
    }
    _cache.clear()
    _cache[key] = (time.time(), res)
    return res
