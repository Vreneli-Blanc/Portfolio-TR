#!/usr/bin/env python3
"""
news_refresh.py — refresh the News Feed tab of the portfolio tracker.

Searches the last 24 hours of news for every portfolio company via the free
GDELT 2.1 DOC API (no API key required), scores stories for materiality,
deduplicates, and writes news.json. Upload news.json next to index.html on
GitHub Pages; the News Feed tab loads it automatically.

Usage:
    python3 news_refresh.py            # writes news.json in the current folder
    python3 news_refresh.py out.json   # custom output path

Optional: schedule it with GitHub Actions (every 6 h) to auto-refresh the feed.
Requires internet access and Python 3.8+ (standard library only).
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# (company name, ticker, country, currency, portfolio weight)
# Identification always uses the company name + country, never the ticker alone.
# SAN = Banco Santander (Spain) and Sanofi (France) are separate entries;
# TEN = Tsakos Energy Navigation and Tenaris are separate entries.
PORTFOLIO = [
    ("Contemporary Amperex Technology CATL", "3750", "China", "HKD", 0.005),
    ("Itochu Corporation", "8001", "Japan", "JPY", 0.01),
    ("Marubeni Corporation", "8002", "Japan", "JPY", 0.01),
    ("Mitsui & Co", "8031", "Japan", "JPY", 0.01),
    ("Sumitomo Corporation", "8053", "Japan", "JPY", 0.01),
    ("Mitsubishi Corporation", "8058", "Japan", "JPY", 0.01),
    ("Subaru Corporation", "7270", "Japan", "JPY", 0.01),
    ("Hitachi", "6501", "Japan", "JPY", 0.01),
    ("Baidu", "9888", "China", "HKD", 0.005),
    ("Xiaomi", "1810", "China", "HKD", 0.005),
    ("Xinyi Solar", "968", "China", "HKD", 0.005),
    ("Alibaba Group", "9988", "China", "HKD", 0.005),
    ("UBTech Robotics", "9880", "China", "HKD", 0.005),
    ("Dobot Robotics", "2432", "China", "HKD", 0.005),
    ("Geekplus", "2590", "China", "HKD", 0.005),
    ("Ares Capital", "ARCC", "USA", "USD", 0.01),
    ("Capital Southwest", "CSWC", "USA", "USD", 0.01),
    ("Hercules Capital", "HTGC", "USA", "USD", 0.01),
    ("Sixth Street Specialty Lending", "TSLX", "USA", "USD", 0.01),
    ("Newmont Corporation", "NEM", "USA", "USD", 0.02),
    ("Century Aluminum", "CENX", "USA", "USD", 0.005),
    ("ACS Actividades de Construccion y Servicios", "ACS", "Spain", "EUR", 0.01),
    ("Allianz SE", "ALV", "Germany", "EUR", 0.01),
    ("Acciona", "ANA", "Spain", "EUR", 0.01),
    ("Baloise Holding", "BALN", "Switzerland", "CHF", 0.01),
    ("Banco Bilbao Vizcaya Argentaria BBVA", "BBVA", "Spain", "EUR", 0.01),
    ("BNP Paribas", "BNP", "France", "EUR", 0.01),
    ("AXA SA", "CS", "France", "EUR", 0.01),
    ("Deutsche Bank", "DBK", "Germany", "EUR", 0.01),
    ("Assicurazioni Generali", "G", "Italy", "EUR", 0.01),
    ("Intesa Sanpaolo", "ISP", "Italy", "EUR", 0.01),
    ("Banco Santander", "SAN", "Spain", "EUR", 0.01),
    ("Swiss Life Holding", "SLHN", "Switzerland", "CHF", 0.01),
    ("Tecnicas Reunidas", "TRE", "Spain", "EUR", 0.01),
    ("UniCredit", "UCG", "Italy", "EUR", 0.01),
    ("Zurich Insurance Group", "ZURN", "Switzerland", "CHF", 0.01),
    ("ABB Ltd", "ABBN", "Switzerland", "CHF", 0.01),
    ("Schneider Electric", "SU", "France", "EUR", 0.01),
    ("Societe Generale", "GLE", "France", "EUR", 0.005),
    ("Amundi", "AMUN", "France", "EUR", 0.01),
    ("AstraZeneca", "AZN", "UK", "GBP", 0.01),
    ("Novartis", "NOVN", "Switzerland", "CHF", 0.01),
    ("Sanofi", "SAN", "France", "EUR", 0.01),
    ("GSK GlaxoSmithKline", "GSK", "UK", "GBP", 0.01),
    ("Siemens Healthineers", "SHL", "Germany", "EUR", 0.01),
    ("bioMerieux", "BIM", "France", "EUR", 0.01),
    ("Apple", "AAPL", "USA", "USD", 0.01),
    ("Alphabet Google", "GOOG", "USA", "USD", 0.01),
    ("Microsoft", "MSFT", "USA", "USD", 0.01),
    ("Intuitive Surgical", "ISRG", "USA", "USD", 0.005),
    ("Baxter International", "BAX", "USA", "USD", 0.005),
    ("Intel", "INTC", "USA", "USD", 0.005),
    ("BlackSky Technology", "BSKY", "USA", "USD", 0.005),
    ("Berkshire Hathaway", "BRK.B", "USA", "USD", 0.01),
    ("American Express", "AXP", "USA", "USD", 0.01),
    ("Nike", "NKE", "USA", "USD", 0.005),
    ("Teekay Tankers", "TNK", "USA", "USD", 0.005),
    ("CMB Tech CMB.TECH", "CMBT", "USA", "USD", 0.005),
    ("Scorpio Tankers", "STNG", "USA", "USD", 0.005),
    ("Tsakos Energy Navigation", "TEN", "USA", "USD", 0.005),
    ("Noble Corporation", "NE", "USA", "USD", 0.005),
    ("Tenaris", "TEN", "USA", "USD", 0.005),
    ("SLB Schlumberger", "SLB", "USA", "USD", 0.005),
    ("Weatherford International", "WFRD", "USA", "USD", 0.005),
    ("GE Vernova", "GEV", "USA", "USD", 0.005),
    ("First Solar", "FSLR", "USA", "USD", 0.005),
    ("NextEra Energy", "NEE", "USA", "USD", 0.01),
    ("Southern Company", "SO", "USA", "USD", 0.01),
    ("Duke Energy", "DUK", "USA", "USD", 0.01),
    ("American Electric Power", "AEP", "USA", "USD", 0.01),
    ("Sempra", "SRE", "USA", "USD", 0.005),
    ("Entergy", "ETR", "USA", "USD", 0.005),
    ("Xcel Energy", "XEL", "USA", "USD", 0.005),
    ("Exelon", "EXC", "USA", "USD", 0.005),
    ("Sterling Infrastructure", "STRL", "USA", "USD", 0.005),
]

MATERIAL_KEYWORDS = {
    "earnings": 3, "profit": 2, "guidance": 3, "outlook": 2, "results": 2,
    "merger": 4, "acquisition": 4, "acquire": 4, "buyout": 4, "takeover": 4,
    "bid for": 3, "stake": 2, "regulation": 3, "regulator": 3, "fine": 3,
    "lawsuit": 3, "litigation": 3, "court": 2, "settlement": 3, "probe": 3,
    "CEO": 3, "CFO": 3, "resigns": 3, "appoints": 2, "management": 1,
    "contract": 3, "deal": 2, "order": 2, "backlog": 2,
    "production": 2, "output": 2, "recall": 3, "strike": 3,
    "dividend": 2, "buyback": 3, "repurchase": 3, "split": 2,
    "trial": 3, "FDA": 3, "approval": 3, "phase 3": 3, "endpoint": 3,
    "downgrade": 2, "upgrade": 2, "target price": 1,
    "default": 3, "bankruptcy": 4, "layoffs": 3, "guidance cut": 4,
    "profit warning": 4, "investigation": 3, "sanctions": 3,
}

RUMOR_WORDS = ("reportedly", "rumor", "rumour", "said to", "could", "may ",
               "might", "considering", "exploring", "talks", "speculation")
OPINION_WORDS = ("analyst", "target price", "price target", "reiterates",
                 "upgrade", "downgrade", "opinion", "why", "best stocks",
                 "should you buy", "yield", "comparison", "vs.")

REPUTABLE_DOMAINS = (
    "reuters.com", "bloomberg.com", "ft.com", "wsj.com", "apnews.com",
    "afp.com", "cnbc.com", "bbc.com", "bbc.co.uk", "nikkei.com",
    "japantimes.co.jp", "scmp.com", "expansion.com", "cincodias.elpais.com",
    "elconfidencial.com", "les echos", "lesechos.fr", "handlsblatt.com",
    "handelsblatt.com", "zonebourse.com", "borsorama.com", "rttnews.com",
    "zacks.com", "stocktwits.com", "sec.gov", "santander.com",
)


def gdelt_search(company, country):
    """Search GDELT for articles about one company in the last 24 hours."""
    # Use the full company name plus country; never rely on the ticker alone.
    query = '"%s" %s' % (company, country)
    params = urllib.parse.urlencode({
        "query": query,
        "mode": "artlist",
        "format": "json",
        "timespan": "24h",
        "maxrecords": 25,
        "sort": "datedesc",
    })
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + params
    req = urllib.request.Request(url, headers={"User-Agent": "portfolio-news/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return data.get("articles", [])
    except Exception as exc:  # network errors must not kill the whole run
        print("  ! %-45s %s" % (company, exc), file=sys.stderr)
        return []


def classify(title):
    t = title.lower()
    if any(w in t for w in RUMOR_WORDS):
        return "Rumor / unconfirmed"
    if any(w in t for w in OPINION_WORDS):
        return "Opinion"
    return "Confirmed"


def categorize(title):
    t = title.lower()
    best, best_score = "General", 0
    for kw, score in MATERIAL_KEYWORDS.items():
        if kw in t and score > best_score:
            best, best_score = kw.capitalize(), score
    return best, best_score


def normalize(title):
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else "news.json"
    candidates = []
    seen = set()

    for name, ticker, country, ccy, weight in PORTFOLIO:
        print("Searching %-45s %s" % (name, ticker))
        for art in gdelt_search(name, country):
            title = (art.get("title") or "").strip()
            url = art.get("url") or ""
            if not title or not url:
                continue
            key = normalize(title)
            if not key or key in seen:
                continue
            seen.add(key)
            category, kw_score = categorize(title)
            domain = urllib.parse.urlparse(url).netloc.lower()
            reputation = 2 if any(d in domain for d in REPUTABLE_DOMAINS) else 0
            # Materiality: keyword strength + portfolio weight + source quality.
            score = kw_score * 2 + weight * 100 + reputation
            if kw_score == 0:
                continue  # skip stories with no price-moving keyword
            seendate = art.get("seendate", "")
            try:
                date = datetime.strptime(seendate, "%Y%m%dT%H%M%SZ").strftime("%d %b %Y %H:%M UTC")
            except ValueError:
                date = seendate
            candidates.append({
                "company": name, "ticker": ticker, "country": country,
                "ccy": ccy, "weight": weight, "category": category,
                "status": classify(title), "title": title, "url": url,
                "source": domain, "date": date, "summary": "",
                "_score": score,
            })
        time.sleep(0.3)  # be polite to the free API

    candidates.sort(key=lambda x: x["_score"], reverse=True)
    top = candidates[:10]
    for c in top:
        c.pop("_score", None)

    payload = {
        "snapshot": datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")
                    + " · window: past 24h · source: GDELT",
        "items": top,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("\nWrote %s with %d stories (from %d candidates)." % (out_path, len(top), len(candidates)))
    print("Upload it next to index.html on GitHub Pages to refresh the News Feed tab.")


if __name__ == "__main__":
    main()
