"""Conservative title matching. News is never used to infer contract value or stage."""
import re
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from headlines import display_title
from sources import DOMAINS, IST, NAMES, OFFICIAL, clean, key, trusted

# Include variant names explicitly. Short words and family names need context.
ALIASES = {
    "tejas": r"(?:tejas|lca) (?:lca )?(?:mk|mark) ?1 ?a", "mk2": r"(?:tejas|lca) (?:mk|mark) ?(?:2|ii)\b",
    "astra": r"astra (?:missile|mk|bvraam)|missile astra", "sudarshan": "sudarshan chakra",
    "zorawar": "zorawar", "amca": "amca|advanced medium combat aircraft", "shakti": "shakti (?:ew|electronic)",
    "htt40": "htt ?40", "apara": "(?:icgs?|vessel) aparajit", "amini": "ins amini",
    "ssn": "(?:indian|indigenous|india s) (?:ssns?|nuclear attack submarines?)",
    "sher": "ak ?203", "dornier": "dornier (?:upgrade|modernisation)", "rudram": "rudra ?m (?:ii|2)",
    "rudram1": "rudra ?m (?:i|1)", "agni": "advanced agni", "agni-p": "agni (?:prime|p)",
    "brahmos": "brahmos|brah mos", "pralay": "pralay", "nirbhay": "nirbhay", "itcm": "itcm",
    "akash": "akash (?:missile|weapon|sam|air defence)", "akash-ng": "akash ng|new generation akash",
    "qrsam": "qrsam", "vsh": "vshorads?", "mp": "mpatgm", "helina": "helina",
    "smart": "supersonic missile assisted release of torpedo", "kusha": "project kusha",
    "bmd": "ballistic missile defence", "mrsam": "mr ?sam", "s400": "s ?400",
    "iadws": "iadws", "nads": "naval anti drone system", "arihant": "ins arihant|arihant class",
    "iac": "ins vikrant", "tedbf": "tedbf|twin engine deck based fighter", "cats": "cats warrior",
    "ghatak": "ghatak (?:uav|ucav|drone)|flying wing demonstrator", "netra": "netra (?:mk|mark) ?(?:2|ii)",
    "eng": "al ?31fp", "su": "su ?30 ?mki", "lch": "prachand|lch helicopters?",
    "c295": "c ?295", "arjun": "arjun (?:mbt )?mk ?1 ?a", "frcv": "frcv", "ficv": "ficv",
    "atags": "atags", "pinaka": "pinaka", "dhanush": "dhanush (?:gun|howitzer|artillery)",
    "uttam": "uttam (?:aesa|radar)", "viru": "virupaksha", "sam": "samyukta (?:ew|electronic)",
    "sat": "gsat ?7b", "cms": "gsat ?7r", "akashteer": "akashteer", "sdr": "coast guard sdr",
    "irsa": "irsa radar", "drones": "military drone technology hub", "cyber": "terrier cyber quest",
    "idex": "idex", "tdf": "technology development fund", "p8i": "p ?8i", "mh60r": "mh ?60r",
    "heauv": "heauv|high endurance autonomous underwater vehicle", "spmb": "mine buriers?",
    "dsc": "diving support craft|dsc a ?2[0-9]",
}
for number in ("17a", "75i", "75", "76", "15", "15a", "15b", "18", "28"):
    ALIASES["p" + number] = r"(?:project|p) ?" + re.sub(r"([a-z])", r" ?\1", number) + (r"(?! i\b)" if number == "75" else "")
for number in ("4", "5", "6"):
    ALIASES["k" + number] = "k ?" + number + " (?:ballistic |slbm |nuclear )?missile"
PATTERNS = {p: re.compile(r"\b(?:" + regex + r")\b") for p, regex in ALIASES.items()}
REJECT = re.compile(r"\b(?:tejas networks|recruitment|vacanc(?:y|ies)|internships?|admit card|syllabus|walk in interview|tenders?|invites applications|apply now|social defence|civil defence|chess|cricket|pocso|in court|share price|stocks to|archives|ipl|bail|merit list|court martial|high court|apply on|technology focus|ceptam|naval materials research laboratory|vehicle research and development|seafarer|drone attack on merchant ship|sailor killed|bail denied|job fair|defence counsel|defence lawyer|exam results|tag page|dairy|poultry|obituary)\b")
INDIA = re.compile(r"\b(?:india|indian|iaf|icgs?|ins|drdo|hal|isro|grse|mazagon|hindustan aeronautics|bharat electronics|bharat dynamics|cochin shipyard|bharat forge|naval dockyard|brahmos|pinaka|amca|tejas|lca|indigenous|rajnath singh|new delhi|modi|adani defence|atmanirbhar|sagar defence)\b")
TOPIC = re.compile(r"\b(?:defen[cs]e|military|drdo|warships?|navy|naval|submarines?|combat|missiles?|rockets?|frigates?|stealth|destroyers?|ballistic|armoured|army|armed forces|fighter|artillery|tanks?|iaf|air force|torpedoes?|coast guard|icg|ammunition|aircraft carrier|weapons?|interceptor|howitzers?|radars?|uavs?|aesa|air defence|tejas|aero india|helicopters?|drones?|aircraft|defence acquisition|psqr|asl[v]?|aerospace)\b")
ACTION = re.compile(r"\b(?:test(?:s|ed|ing)?|trials?|orders?|procure\w*|contract\w*|win[s]?|won|signs?|inks?|deal[s]?|clears?|cleared|agree\w*|delivery|deliver\w*|induct\w*|deploy\w*|launch\w*|develop\w*|produc\w*|build\w*|awards?|manufactur\w*|upgrade\w*|export\w*|request\w*|prototype\w*|negotiat\w*|acqui\w*|commission\w*|approve\w*|flight|successfully|partnership|programme|engine|bidder|transfer|selected|signed|complet\w*|rollout|unveil\w*|present\w*|delays?|target\w*|l1|go ahead)\b")


def normal(title):
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


# General coverage must name a capability and a concrete development.
# A publisher name, service or politician on its own is not a project.
NOISE = re.compile(
    r"\b(?:bharat ?net|tejas networks?|zorawar singh|tejas express|fibre broadband|broadband routers?|"
    r"armed forces tribunal|aft ruling|disciplinary|red ink entry|court ruling|hc overturns|"
    r"removed from (?:the )?.{0,50}post|plea|petition|court case|"
    r"lauds?|pays? tribute|tributes?|community s contributions?|graces?|assumes charge|"
    r"takes over as|flag day|graduation parade|centenary|beauty pageant|mrs india|"
    r"tagged under|latest (?:news|updates) on|news updates photos|photo gallery|"
    r"jobs?|syllabus|job openings|sports|rankings|stock market|opinion|editorial|folly|"
    r"from record exports|power play|worry for india|year in review|year ender|"
    r"debates? .{0,55}induction|doesn t want|makes history|amid calls for)\b")
HARDWARE = re.compile(
    r"\b(?:warships?|submarines?|missiles?|rockets?|frigates?|destroyers?|armoured|"
    r"fighter[s]?|artillery|tanks?|torpedoes?|ammunition|ammunitions|weapons?|interceptors?|"
    r"howitzers?|radars?|uavs?|aesa|air defence|helicopters?|drones?|aircraft|trainer jets?|"
    r"satellites?|patrol vessels?|ships?|craft|corvettes?|rifles?|robots?|engines?|"
    r"electronic warfare|stealth|canisters?|airlifters?|aerostats?|lmgs?|naval systems?|"
    r"defence (?:projects?|platforms?|equipment|acquisition|production|exports?|procurement)|"
    r"military (?:systems?|equipment|technology|hardware)|ai model|underwater systems?)\b")
DEVELOPMENT = re.compile(
    r"\b(?:tests?|tested|test fires?|trials?|procure\w*|contracts?|orders?|deals?|clearance|"
    r"clears?|cleared|signs?|signed|inks?|agreements?|deliver\w*|induct\w*|deploy\w*|launch\w*|"
    r"develops?|developed|production|built|builds?|wins?|won|awards?|manufactures?|export\w*|"
    r"upgrades?|upgraded|requests?|prototype\w*|negotiat\w*|acqui\w*|commission\w*|approv\w*|"
    r"partners?|partnership|rollout|rolls out|unveil\w*|delays?|target\w*|bid\w*|"
    r"select\w*|sets up|enters service|hands? over|handed over|supply|supplies|"
    r"receives?|gets|make|procures?|showcases?|displays?|inaugurates?|overhaul\w*|"
    r"green lights?|advances|joins|secures?|invests?|expands?|completes?)\b")
LISTING = re.compile(r"/(?:tags?|topics?|categories|category|search|archives?|authors?|keywords?|news-by-topic)(?:/|$)", re.I)


def match(title, official=False):
    text = normal(title)
    if title.count("+") > 1 or len(text) < 20 or REJECT.search(text) or NOISE.search(text) or "| Tag |" in title:
        return None
    matched = [p for p, pattern in PATTERNS.items() if pattern.search(text)]
    if not official and not matched and not INDIA.search(normal(title.split(". ")[0])):
        return None
    if not (official or INDIA.search(text) or set(matched) - {"s400", "mrsam", "bmd", "c295", "mh60r", "eng", "idex"}):
        return None
    if official and "hadr" in text.split() and re.search(r"\b(?:launch|deploy|commenc|complet)\w*", text):
        return ""
    if not matched and not ((official or TOPIC.search(text)) and HARDWARE.search(text) and DEVELOPMENT.search(text)):
        return None
    if matched and not (ACTION.search(text) or DEVELOPMENT.search(text)):
        return None
    if not official and re.search(r"\btejas\b", text) and not re.search(
            r"\b(?:iaf|air force|hal|jet|jets|aircraft|fighter|lca|mk|mark|aerospace|drdo)\b", text):
        return None
    if len(matched) == 1 and ACTION.search(text) and not re.search(r"\b(?:folly|opinion|explained|why|vs|roundup|recap|year in review|could|may|might|rumour|plans to|eyes|likely to)\b", text) and "?" not in title:
        return matched[0]
    return ""  # Relevant general coverage, but not a project event.


def date_of(value):
    if not value:
        return None
    for parse in (datetime.fromisoformat, lambda s: datetime.strptime(s, "%d %b %Y"),
                  lambda s: datetime.strptime(s, "%d/%m/%Y"), parsedate_to_datetime):
        try:
            stamp = parse(value)
            return (stamp if stamp.tzinfo else stamp.replace(tzinfo=IST)).astimezone(IST)
        except (TypeError, ValueError, OverflowError):
            pass


def accept(sid, title, link, stamp, via, now):
    # Index dates can reflect re-crawling an old government release.
    if sid in OFFICIAL and via != "direct":
        return
    title = clean(title)
    # A syndication suffix such as "- India Today" is not evidence of Indian involvement.
    title = re.sub(r"\s+[-–—|]\s+(?:the )?" + re.escape(NAMES[sid]) + r"$", "", title, flags=re.I)
    pub = date_of(stamp)
    if not pub or pub > now + timedelta(minutes=5) or pub < now - timedelta(days=45) or len(title)>330:
        return
    domains = ["news.google.com"] if via == "index" else [DOMAINS[sid]]
    if sid == "drdo" and via == "direct":
        domains.append("pib.gov.in")
    if not trusted(link, *domains):
        return
    official = sid in OFFICIAL and via == "direct"
    if via == "index" and len(title.split()) < 6 and not DEVELOPMENT.search(normal(title)):
        return
    project = match(title, official)
    if project is None:
        return
    parts = urlsplit(link)
    if via == "direct" and (not parts.path.strip("/") or LISTING.search(parts.path)):
        return
    if via == "index" and not parts.path.startswith(("/rss/articles/", "/articles/", "/read/")):
        return
    title = display_title(title)
    query = [(k,v) for k,v in parse_qsl(parts.query) if not k.startswith("utm_") and k not in ("amp", "oc")]
    url = urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode(query),""))
    return dict(id=key(sid + "|" + url), title=title, url=url, publisher=NAMES[sid],
                source_id=sid, verification="OFFICIAL" if official else "REPORTED",
                via=via, published_raw=pub.isoformat(), fetched_at=now.isoformat(), project=project)
