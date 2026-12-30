import json, os, re, html, time, urllib.request, datetime
import xml.etree.ElementTree as ET_XML

G, BBC, ET = "https://www.theguardian.com/", "https://feeds.bbci.co.uk/news/", "https://economictimes.indiatimes.com/"
# Several feeds per topic, so a blocked or short source can be replaced by the next one.
TOPICS = {
    "Geopolitics": [G + "world/rss", BBC + "world/rss.xml"],
    "India": [G + "world/india/rss", BBC + "world/asia/india/rss.xml"],
    "Finance": [G + "business/banking/rss", ET + "industry/banking/finance/rssfeeds/13358259.cms", G + "money/rss"],
    "Markets": [G + "business/stock-markets/rss", ET + "markets/rssfeeds/1977021501.cms"],
    "Economy": [G + "business/economics/rss", ET + "news/economy/rssfeeds/1373380680.cms"],
    "Business": [G + "business/rss", BBC + "business/rss.xml"],
    "Policy": [G + "politics/rss", BBC + "politics/rss.xml"],
    "Education": [G + "education/rss", BBC + "education/rss.xml"],
    "Technology": [G + "technology/rss", BBC + "technology/rss.xml"],
    "Science": [G + "science/rss", BBC + "science_and_environment/rss.xml"],
    "Environment": [G + "environment/rss", G + "environment/climate-crisis/rss"],
    "Health": [G + "society/health/rss", BBC + "health/rss.xml"],
    "Law": [G + "law/rss", G + "world/human-rights/rss"],
    "Sports": [G + "sport/rss", "https://feeds.bbci.co.uk/sport/rss.xml"],
    "Culture": [G + "culture/rss", BBC + "entertainment_and_arts/rss.xml"],
}

def get_json(req):
    return json.load(urllib.request.urlopen(req, timeout=120))

def page(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TRYPER personal reader)"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")

def full_text(source):
    """Return the whole article, or "" if it is restricted or incomplete."""
    if re.search(r'"isAccessibleForFree"\s*:\s*"?false', source, re.I):
        return ""
    found = re.search(r'"articleBody"\s*:\s*("(?:[^"\\]|\\.)*")', source)
    if found:
        text = json.loads(found.group(1), strict=False)
    else:
        block = re.search(r"<article\b.*?</article>", source, re.S)
        paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", block.group(0), re.S) if block else []
        text = " ".join(re.sub(r"<[^>]+>", "", p) for p in paragraphs)
    text = html.unescape(text).strip()
    return text if len(text.split()) >= 250 else ""

def articles(feeds):
    results, seen = [], set()
    for feed in feeds:
        try:
            items = ET_XML.fromstring(page(feed).encode()).findall(".//item")[:30]
        except Exception as e:
            print("  feed failed:", feed, e)
            continue
        for item in items:
            if len(results) == 5:
                return results
            link = item.findtext("link", "").strip()
            if link in seen or "/live/" in link:
                continue
            seen.add(link)
            try:
                text = full_text(page(link))
            except Exception:
                continue
            if text:
                results.append({"webUrl": link, "fields": {"headline": item.findtext("title", ""), "bodyText": text}})
    return results

def summarise(items):
    prompt = """For EACH article below, in the same order, write an original summary in your own words as 3 paragraphs of about 100 words each, plain ASCII, no quotations, using only facts from that article. The first paragraph must make sense alone. Add a headline and one question answerable from the first paragraph.
Reply as JSON: [{"headline":"","paragraphs":["","",""],"quiz":{"q":"","options":["","",""],"answer":0}}]

""" + "\n\n".join(f"ARTICLE {n}: {i['fields']['headline']}\n{i['fields']['bodyText']}" for n, i in enumerate(items, 1))
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    reply = get_json(urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]}))
    return json.loads(reply["candidates"][0]["content"]["parts"][0]["text"])

def write_stories(items):
    for attempt in range(4):
        try:
            done = summarise(items)
            if len(done) == len(items):
                return [{**d, "link": i["webUrl"]} for d, i in zip(done, items)]
            print("  incomplete reply, retrying")
        except Exception as e:
            print("  summary failed, retrying:", e)
        time.sleep(30 * (attempt + 1))
    return []

def previous():
    """Yesterday's published stories, used only to fill a topic that falls short."""
    try:
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
        old = json.loads(page(f"https://{owner.lower()}.github.io/{repo}/news.json"))
        return {t["name"]: t["stories"] for t in old["topics"]}
    except Exception:
        return {}

old, topics = previous(), []
for name, feeds in TOPICS.items():
    items = articles(feeds)
    stories = write_stories(items) if items else []
    links = {s["link"] for s in stories}
    stories += [s for s in old.get(name, []) if s["link"] not in links][:5 - len(stories)]
    print(f"{name}: {len(stories)} of 5 stories")
    topics.append({"name": name, "stories": stories})
    time.sleep(15)  # stay within free rate limits

if sum(len(t["stories"]) for t in topics) < 3:
    raise SystemExit("Fewer than 3 stories; keeping the previous site")
today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
json.dump({"date": today.strftime("%d %B %Y"), "topics": topics}, open("news.json", "w"))
