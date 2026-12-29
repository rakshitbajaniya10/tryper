import json, os, re, html, time, urllib.request, datetime
import xml.etree.ElementTree as ET_XML

BBC, ET = "https://feeds.bbci.co.uk/news/", "https://economictimes.indiatimes.com/"
TOPICS = {
    "Geopolitics": BBC + "world/rss.xml", "India": BBC + "world/asia/india/rss.xml",
    "Finance": ET + "industry/banking/finance/rssfeeds/13358259.cms",
    "Markets": ET + "markets/rssfeeds/1977021501.cms",
    "Economy": ET + "news/economy/rssfeeds/1373380680.cms",
    "Business": BBC + "business/rss.xml", "Policy": BBC + "politics/rss.xml",
    "Education": BBC + "education/rss.xml", "Technology": BBC + "technology/rss.xml",
    "Science and environment": BBC + "science_and_environment/rss.xml", "Health": BBC + "health/rss.xml",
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

def articles(feed):
    results = []
    for item in ET_XML.fromstring(page(feed).encode()).findall(".//item")[:20]:
        link = item.findtext("link", "").strip()
        try:
            text = full_text(page(link))
        except Exception:
            continue
        if text:
            results.append({"webUrl": link, "fields": {"headline": item.findtext("title", ""), "bodyText": text}})
        if len(results) == 5:
            break
    if not results:
        raise ValueError("no unrestricted full articles found")
    return results

def summarise(items):
    prompt = """For EACH article below, in the same order, write an original summary in your own words as 3 paragraphs of about 100 words each, plain ASCII, no quotations, using only facts from that article. The first paragraph must make sense alone. Add a headline and one question answerable from the first paragraph.
Reply as JSON: [{"headline":"","paragraphs":["","",""],"quiz":{"q":"","options":["","",""],"answer":0}}]

""" + "\n\n".join(f"ARTICLE {n}: {i['fields']['headline']}\n{i['fields']['bodyText'][:4000]}" for n, i in enumerate(items, 1))
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    reply = get_json(urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]}))
    return json.loads(reply["candidates"][0]["content"]["parts"][0]["text"])

topics = []
for name, query in TOPICS.items():
    try:
        items = articles(query)
        stories = [{**s, "link": i["webUrl"]} for s, i in zip(summarise(items), items)]
        topics.append({"name": name, "stories": stories})
    except Exception as e:
        print(name, "failed:", e)
    time.sleep(15)  # stay within free rate limits

if not topics:
    raise SystemExit("No topics were created")
today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
json.dump({"date": today.strftime("%d %B %Y"), "topics": topics}, open("news.json", "w"))
