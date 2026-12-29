import json, os, re, urllib.request, datetime, xml.etree.ElementTree as ET

BBC = "https://feeds.bbci.co.uk/news/"
HINDU = "https://www.thehindu.com/"
FEEDS = {  # the first three are the daily practice
    "India": HINDU + "news/national/feeder/default.rss",
    "Markets": HINDU + "business/markets/feeder/default.rss",
    "World": BBC + "world/rss.xml",
    "Economy": HINDU + "business/Economy/feeder/default.rss",
    "Business": BBC + "business/rss.xml",
    "Education": BBC + "education/rss.xml",
}

def read(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TRYPER"})
    items = ET.fromstring(urllib.request.urlopen(req, timeout=30).read()).findall(".//item")[:8]
    text = lambda i, t: re.sub(r"<[^>]+>", "", i.findtext(t) or "").strip()
    return [(text(i, "title"), text(i, "description")[:300], text(i, "link")) for i in items]

def summarise(name, items):
    prompt = f"""Below are today's {name} news headlines and descriptions. Write 3 paragraphs of about 100 words each, in your own words, plain ASCII, no quotations, covering the most important items. Use only facts given below; never add details. Add 2 recall questions answerable from the first paragraph alone.
Reply as JSON: {{"paragraphs":["","",""],"quiz":[{{"q":"","options":["","",""],"answer":0}}]}}

""" + "\n".join(f"- {t}: {d}" for t, d, _ in items)
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    reply = json.load(urllib.request.urlopen(req, timeout=120))
    return json.loads(reply["candidates"][0]["content"]["parts"][0]["text"])

sections = []
for name, url in FEEDS.items():
    try:
        items = read(url)
        sections.append({"name": name, **summarise(name, items), "links": [l for _, _, l in items[:4]]})
    except Exception as e:
        print(name, "failed:", e)

if not sections:
    raise SystemExit("No sections were created")
today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
json.dump({"date": today.strftime("%d %B %Y"), "sections": sections}, open("news.json", "w"))
