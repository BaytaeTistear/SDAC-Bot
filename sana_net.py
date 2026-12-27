"""Reads other websites for the plugins: alerts, searches, counters and crypto.

Server admins can type any feed address, so fetch() only ever connects to
public internet addresses: it looks the name up itself, refuses private ones,
and connects to exactly the address it checked, also after a redirect.

Keys are optional and come from Sana's environment file. A source without its
key raises SourceProblem with a message the server's admin can act on.
"""

import base64
import html
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
import time
import xml.etree.ElementTree as ElementTree
from urllib.parse import quote, urlencode, urljoin, urlsplit

MAX_BYTES = 6 * 1024 * 1024
TIMEOUT = 12
AGENT = "Sana-Chan-Bot/1 (Discord bot)"
_tokens = {}
_token_lock = threading.Lock()
_cache = {}


class SourceProblem(Exception):
    """Something couldn't be read, with a reason a person can act on."""


def public_address(host, port):
    """An internet address of this name, or SourceProblem if it has none that is public."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise SourceProblem(f"There is no website at {host}.") from None
    for _family, _kind, _protocol, _name, address in found:
        ip = ipaddress.ip_address(address[0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise SourceProblem("That address isn't on the public internet.")
    return found[0][4][0]


class _Connection(http.client.HTTPSConnection):
    """Connects to the address that was checked, but asks for the website by name."""

    def __init__(self, host, port, address, secure):
        super().__init__(host, port, timeout=TIMEOUT, context=ssl.create_default_context())
        self.address, self.secure = address, secure

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), self.timeout)
        if self.secure:
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)


def fetch(url, headers=None, body=None, method=None):
    """The answer's bytes. Raises SourceProblem for anything but success."""
    headers = {"User-Agent": AGENT, "Accept": "*/*", **(headers or {})}
    for _hop in range(5):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            raise SourceProblem("Use a full address that starts with https://.")
        secure = parts.scheme == "https"
        try:
            port = parts.port or (443 if secure else 80)
        except ValueError:
            raise SourceProblem("That address has a wrong port.") from None
        if port not in (80, 443, 8080, 8443):
            raise SourceProblem("Only normal website addresses work here.")
        connection = _Connection(parts.hostname, port, public_address(parts.hostname, port), secure)
        try:
            path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._") + (f"?{parts.query}" if parts.query else "")
            connection.request(method or ("POST" if body is not None else "GET"), path, body=body, headers=headers)
            answer = connection.getresponse()
            if answer.status in (301, 302, 303, 307, 308) and answer.getheader("Location"):
                target = urljoin(url, answer.getheader("Location"))
                if urlsplit(target).hostname != parts.hostname:
                    headers = {key: value for key, value in headers.items() if key.lower() not in ("authorization", "client-id", "x-api-key")}
                url = target
                continue
            data = answer.read(MAX_BYTES + 1)
        except (OSError, http.client.HTTPException, ValueError):
            raise SourceProblem(f"{parts.hostname} didn't answer.") from None
        finally:
            connection.close()
        if answer.status == 404:
            raise SourceProblem("It couldn't be found. Check the name.")
        if answer.status == 429:
            raise SourceProblem(f"{parts.hostname} is getting too many requests. Sana will try again later.")
        if not 200 <= answer.status < 300:
            raise SourceProblem(f"{parts.hostname} refused it ({answer.status}).")
        if len(data) > MAX_BYTES:
            raise SourceProblem("That page is too big to read.")
        return data
    raise SourceProblem("That address keeps sending Sana somewhere else.")


def fetch_json(url, headers=None, body=None):
    data = fetch(url, {"Accept": "application/json", **(headers or {})}, body)
    try:
        return json.loads(data)
    except ValueError:
        raise SourceProblem(f"{urlsplit(url).hostname} sent something unreadable.") from None


def cached(key, seconds, work):
    """The same answer again for a while, so busy servers don't ask twice."""
    now = time.monotonic()
    found = _cache.get(key)
    if found and found[0] > now:
        return found[1]
    value = work()
    if len(_cache) > 500:
        for old in [name for name, row in list(_cache.items()) if row[0] <= now]:
            _cache.pop(old, None)
    _cache[key] = (now + seconds, value)
    return value


def key_for(*names):
    """These settings from the environment, or SourceProblem naming what's missing."""
    values = [os.getenv(name, "").strip() for name in names]
    missing = [name for name, value in zip(names, values) if not value]
    if missing:
        raise SourceProblem("The bot's owner has to set up a key for this first (" + ", ".join(missing) + ").")
    return values


def app_token(name, url, client_id, secret, basic=False):
    """A sign-in token for a site's official interface, kept until it runs out."""
    with _token_lock:
        token, until = _tokens.get(name, ("", 0))
        if token and until > time.monotonic():
            return token
        fields = {"grant_type": "client_credentials"}
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if basic:
            headers["Authorization"] = "Basic " + base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        else:
            fields.update(client_id=client_id, client_secret=secret)
        answer = fetch_json(url, headers, urlencode(fields).encode())
        token = str(answer.get("access_token") or "")
        if not token:
            raise SourceProblem("The key for this wasn't accepted. The bot's owner has to check it.")
        _tokens[name] = (token, time.monotonic() + max(60, int(answer.get("expires_in") or 3600) - 120))
        return token


def last_part(value, pattern):
    """The account name in a link or typed by itself, or ""."""
    text = str(value or "").strip().split("?")[0].rstrip("/")
    text = text.rsplit("/", 1)[-1].lstrip("@") if "/" in text else text.lstrip("@")
    return text if re.fullmatch(pattern, text) else ""


# -- feeds -----------------------------------------------------------------

def _tag(element):
    return element.tag.rsplit("}", 1)[-1].lower() if isinstance(element.tag, str) else ""


def _child(element, *names):
    return next((child for name in names for child in element if _tag(child) == name), None)


def _text(element, *names):
    found = _child(element, *names)
    return " ".join("".join(found.itertext()).split()) if found is not None else ""


def plain(text, limit=300):
    """HTML as short plain text."""
    text = html.unescape(re.sub(r"<[^>]*>", " ", html.unescape(str(text or ""))))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _picture(entry):
    for element in entry.iter():
        name, kind = _tag(element), str(element.get("type") or element.get("medium") or "")
        address = element.get("url") or element.get("href") or ""
        if address.startswith("http") and (name == "thumbnail" or (name in ("enclosure", "content", "image") and kind.startswith("image"))):
            return address
    found = re.search(r"<img[^>]+src=[\"'](https?://[^\"']+)", html.unescape(_text(entry, "encoded", "description", "content")))
    return found.group(1) if found else ""


def read_feed(data):
    """{"name", "entries"} from an RSS or Atom feed, newest first as the feed has them."""
    if b"<!ENTITY" in data[:20000].upper():
        raise SourceProblem("That feed can't be read safely.")
    try:
        root = ElementTree.fromstring(data)
    except (ElementTree.ParseError, ValueError):
        raise SourceProblem("That address isn't an RSS feed.") from None
    top = _child(root, "channel") if _tag(root) in ("rss", "rdf") else root
    if top is None or _tag(root) not in ("rss", "rdf", "feed"):
        raise SourceProblem("That address isn't an RSS feed.")
    entries = []
    for entry in root.iter():
        if _tag(entry) not in ("item", "entry"):
            continue
        link = _text(entry, "link")
        if not link:
            links = [child for child in entry if _tag(child) == "link" and child.get("href")]
            best = next((child for child in links if child.get("rel") in (None, "alternate")), links[0] if links else None)
            link = best.get("href") if best is not None else ""
        if not link.startswith(("http://", "https://")):
            link = ""
        key = _text(entry, "guid", "id") or link or _text(entry, "title")
        if key:
            entries.append({"key": key[:300], "title": plain(_text(entry, "title"), 200), "link": link,
                            "text": plain(_text(entry, "description", "summary", "encoded", "content")), "image": _picture(entry)})
    return {"name": plain(_text(top, "title"), 100), "entries": entries[:30]}


# -- alerts ----------------------------------------------------------------
# Each source has a find_ function, which turns what an admin typed into the
# account to follow, and a new_ function, which returns its latest entries.

def find_feed(value):
    feed = read_feed(fetch(value))
    return {"id": value, "name": feed["name"] or urlsplit(value).hostname}


def new_feed(account):
    return read_feed(fetch(account["id"]))["entries"]


def find_youtube(value):
    text = str(value or "").strip()
    found = re.search(r"\b(UC[\w-]{22})\b", text)
    if not found:
        name = last_part(text, r"[\w.\-·]{2,60}")
        if not name:
            raise SourceProblem("Use a channel link or a name like @YouTube.")
        page = fetch(f"https://www.youtube.com/@{quote(name)}", {"Accept-Language": "en"}).decode("utf-8", "replace")
        found = re.search(r'"externalId":"(UC[\w-]{22})"', page) or re.search(r"/channel/(UC[\w-]{22})\"", page)
        if not found:
            raise SourceProblem("There is no YouTube channel with that name.")
    channel = found.group(1)
    feed = read_feed(fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel}"))
    return {"id": channel, "name": feed["name"] or "YouTube"}


def new_youtube(account):
    return read_feed(fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={account['id']}"))["entries"]


def _twitch(path, **query):
    client_id, secret = key_for("SANA_TWITCH_CLIENT_ID", "SANA_TWITCH_CLIENT_SECRET")
    token = app_token("twitch", "https://id.twitch.tv/oauth2/token", client_id, secret)
    return fetch_json(f"https://api.twitch.tv/helix/{path}?{urlencode(query)}", {"Client-Id": client_id, "Authorization": f"Bearer {token}"}).get("data") or []


def find_twitch(value):
    login = last_part(value, r"\w{2,30}").lower()
    users = _twitch("users", login=login) if login else []
    if not users:
        raise SourceProblem("There is no Twitch channel with that name.")
    return {"id": users[0]["id"], "login": users[0]["login"], "name": users[0]["display_name"]}


def new_twitch(account):
    return [{"key": row["id"], "title": plain(row.get("title"), 200), "link": f"https://twitch.tv/{account['login']}",
             "text": plain(f"Playing {row['game_name']}") if row.get("game_name") else "",
             "image": str(row.get("thumbnail_url") or "").replace("{width}", "640").replace("{height}", "360")}
            for row in _twitch("streams", user_id=account["id"]) if row.get("type") == "live"]


def _kick(name):
    return fetch_json(f"https://kick.com/api/v2/channels/{quote(name)}")


def find_kick(value):
    name = last_part(value, r"[\w-]{2,40}").lower()
    if not name:
        raise SourceProblem("Use a Kick channel name or link.")
    channel = _kick(name)
    return {"id": channel["slug"], "name": (channel.get("user") or {}).get("username") or channel["slug"]}


def new_kick(account):
    live = _kick(account["id"]).get("livestream") or {}
    if not live.get("is_live"):
        return []
    thumbnail = live.get("thumbnail")
    return [{"key": str(live["id"]), "title": plain(live.get("session_title"), 200), "link": f"https://kick.com/{account['id']}", "text": "",
             "image": (thumbnail.get("url") or "") if isinstance(thumbnail, dict) else ""}]


BLUESKY = "https://public.api.bsky.app/xrpc/"


def find_bluesky(value):
    name = last_part(value, r"[\w.:-]{3,100}")
    if not name:
        raise SourceProblem("Use an account name such as bsky.app.")
    if "." not in name and not name.startswith("did:"):
        name += ".bsky.social"
    try:
        profile = fetch_json(f"{BLUESKY}app.bsky.actor.getProfile?actor={quote(name)}")
    except SourceProblem:
        raise SourceProblem("There is no Bluesky account with that name.") from None
    return {"id": profile["did"], "name": plain(profile.get("displayName"), 100) or profile["handle"]}


def new_bluesky(account):
    rows = fetch_json(f"{BLUESKY}app.bsky.feed.getAuthorFeed?actor={quote(account['id'])}&limit=20&filter=posts_no_replies").get("feed") or []
    entries = []
    for row in rows:
        post, repost = row["post"], "reasonRepost" in str((row.get("reason") or {}).get("$type"))
        if "reasonPin" in str((row.get("reason") or {}).get("$type")):
            continue
        embed = post.get("embed") or {}
        images = embed.get("images") or (embed.get("media") or {}).get("images") or []
        entries.append({
            "key": post["uri"] + (":repost" if repost else ""), "title": plain(post["record"].get("text"), 200), "text": "", "repost": repost,
            "link": f"https://bsky.app/profile/{post['author']['handle']}/post/{post['uri'].rsplit('/', 1)[-1]}",
            "image": images[0].get("fullsize", "") if images else ""})
    return entries


def _reddit(path):
    client_id, secret = key_for("SANA_REDDIT_CLIENT_ID", "SANA_REDDIT_CLIENT_SECRET")
    token = app_token("reddit", "https://www.reddit.com/api/v1/access_token", client_id, secret, basic=True)
    return fetch_json(f"https://oauth.reddit.com/{path}", {"Authorization": f"Bearer {token}"}).get("data") or {}


def find_reddit(value):
    text = re.sub(r"^.*?(?:/r/|^r/)", "", str(value or "").strip()).split("/")[0]
    if not re.fullmatch(r"\w{2,21}", text):
        raise SourceProblem("Use a subreddit name such as anime.")
    about = _reddit(f"r/{text}/about?raw_json=1")
    if not about.get("display_name"):
        raise SourceProblem("There is no subreddit with that name.")
    return {"id": about["display_name"], "name": f"r/{about['display_name']}", "adult": bool(about.get("over18"))}


def new_reddit(account):
    entries = []
    for child in _reddit(f"r/{account['id']}/new?limit=20&raw_json=1").get("children") or []:
        post = child["data"]
        images = (post.get("preview") or {}).get("images") or []
        entries.append({"key": post["name"], "title": plain(post.get("title"), 200), "text": plain(post.get("selftext")),
                        "link": "https://www.reddit.com" + post["permalink"], "adult": bool(post.get("over_18")),
                        "image": images[0]["source"]["url"] if images and not post.get("over_18") and not post.get("spoiler") else ""})
    return entries


def find_podcast(value):
    text = str(value or "").strip()
    if text.startswith("http") and "podcasts.apple.com" not in text:
        return find_feed(text)
    number = re.search(r"/id(\d+)", text)
    query = f"lookup?entity=podcast&id={number.group(1)}" if number else "search?" + urlencode({"media": "podcast", "limit": 1, "term": text})
    rows = [row for row in fetch_json("https://itunes.apple.com/" + query).get("results") or [] if row.get("feedUrl")]
    if not rows:
        raise SourceProblem("There is no podcast with that name.")
    return {"id": rows[0]["feedUrl"], "name": rows[0].get("collectionName") or text}


FINDERS = {
    "youtube": find_youtube, "twitch": find_twitch, "kick": find_kick, "bluesky": find_bluesky, "reddit": find_reddit, "podcast": find_podcast,
    "rss": find_feed, "tiktok": find_feed, "twitter": find_feed, "instagram": find_feed,
}
LATEST = {"youtube": new_youtube, "twitch": new_twitch, "kick": new_kick, "bluesky": new_bluesky, "reddit": new_reddit}


def _tidy(function, argument):
    """Run it, and turn an answer that isn't shaped as expected into a SourceProblem."""
    try:
        return function(argument)
    except (KeyError, IndexError, TypeError, AttributeError):
        raise SourceProblem("The website answered with something Sana doesn't understand.") from None


def find_account(source, value):
    """The account behind what an admin typed: {"id", "name", ...}."""
    return _tidy(FINDERS[source], str(value or "").strip())


def latest_entries(source, account):
    """What it posted lately, newest first. For live channels: the current stream, if any."""
    key = f"latest:{source}:{account['id']}"
    return cached(key, 45, lambda: _tidy(LATEST.get(source, new_feed), account))


# -- searches --------------------------------------------------------------
# Each returns {"title", "url", "text", "image", "facts": [(name, value)]}, or None.

def search_kitsu(kind, term):
    query = urlencode({"filter[text]": term, "page[limit]": 5})
    rows = fetch_json(f"https://kitsu.io/api/edge/{kind}?{query}", {"Accept": "application/vnd.api+json"}).get("data") or []
    rows = [row for row in rows if row["attributes"].get("ageRating") != "R18" and not row["attributes"].get("nsfw")]
    if not rows:
        return None
    about = rows[0]["attributes"]
    count = about.get("episodeCount") if kind == "anime" else about.get("chapterCount")
    return {
        "title": about.get("canonicalTitle") or term, "url": f"https://kitsu.io/{kind}/{about.get('slug') or rows[0]['id']}",
        "text": plain(about.get("synopsis"), 900), "image": (about.get("posterImage") or {}).get("medium", ""),
        "facts": [("Score", f"{float(about['averageRating']) / 10:.1f} of 10" if about.get("averageRating") else ""),
                  ("Episodes" if kind == "anime" else "Chapters", str(count or "")), ("Status", str(about.get("status") or "").title()),
                  ("Started", str(about.get("startDate") or ""))]}


def search_pokemon(term):
    name = re.sub(r"[^a-z0-9-]", "", term.lower().replace(" ", "-"))
    if not name:
        return None
    try:
        found = fetch_json(f"https://pokeapi.co/api/v2/pokemon/{name}")
    except SourceProblem as error:
        if "couldn't be found" in str(error):
            return None
        raise
    title = found["name"].replace("-", " ").title()
    art = ((found["sprites"].get("other") or {}).get("official-artwork") or {}).get("front_default") or found["sprites"].get("front_default")
    return {
        "title": f"#{found['id']} {title}", "url": f"https://www.pokemon.com/us/pokedex/{found['species']['name']}", "text": "", "image": art or "",
        "facts": [("Type", ", ".join(row["type"]["name"].title() for row in found["types"])),
                  ("Abilities", ", ".join(row["ability"]["name"].replace("-", " ").title() for row in found["abilities"])),
                  ("Height", f"{found['height'] / 10} m"), ("Weight", f"{found['weight'] / 10} kg"),
                  *((row["stat"]["name"].replace("-", " ").title().replace("Hp", "HP"), str(row["base_stat"])) for row in found["stats"])]}


def search_urban(term):
    rows = fetch_json("https://api.urbandictionary.com/v0/define?" + urlencode({"term": term})).get("list") or []
    if not rows:
        return None
    clean = lambda text: str(text or "").replace("[", "").replace("]", "")
    return {"title": rows[0]["word"], "url": rows[0]["permalink"], "text": plain(clean(rows[0]["definition"]), 1200), "image": "",
            "facts": [("Example", plain(clean(rows[0].get("example")), 600))]}


def search_youtube(term):
    key, = key_for("SANA_YOUTUBE_API_KEY")
    rows = fetch_json("https://www.googleapis.com/youtube/v3/search?" + urlencode(
        {"part": "snippet", "type": "video", "maxResults": 1, "safeSearch": "moderate", "q": term, "key": key})).get("items") or []
    if not rows:
        return None
    about = rows[0]["snippet"]
    return {"title": plain(about["title"], 200), "url": f"https://www.youtube.com/watch?v={rows[0]['id']['videoId']}", "text": plain(about.get("description")),
            "image": about["thumbnails"]["high"]["url"], "facts": [("Channel", plain(about.get("channelTitle"), 100))]}


def search_twitch(term):
    rows = _twitch("search/channels", query=term, first=1)
    if not rows:
        return None
    row = rows[0]
    return {"title": row["display_name"], "url": f"https://twitch.tv/{row['broadcaster_login']}", "text": plain(row.get("title")),
            "image": row.get("thumbnail_url") or "", "facts": [("Live now", "Yes" if row.get("is_live") else "No"), ("Category", row.get("game_name") or "")]}


def search_imgur(term):
    key, = key_for("SANA_IMGUR_CLIENT_ID")
    rows = fetch_json("https://api.imgur.com/3/gallery/search/?" + urlencode({"q": term}), {"Authorization": f"Client-ID {key}"}).get("data") or []
    row = next((row for row in rows if row.get("nsfw") is False), None)
    if row is None:
        return None
    image = (row.get("images") or [row])[0]
    return {"title": plain(row.get("title"), 200) or term, "url": row["link"], "text": "",
            "image": image["link"] if str(image.get("type")).startswith("image") else "", "facts": []}


SEARCHES = {
    "anime": lambda term: search_kitsu("anime", term), "manga": lambda term: search_kitsu("manga", term), "pokemon": search_pokemon,
    "urban": search_urban, "youtube": search_youtube, "twitch": search_twitch, "imgur": search_imgur,
}


def search(kind, term):
    return cached(f"search:{kind}:{term.casefold()}", 600, lambda: _tidy(SEARCHES[kind], term))


# -- numbers ---------------------------------------------------------------

def coin(name, currency="usd"):
    """A cryptocurrency's numbers, by its name, symbol or CoinGecko ID."""
    def look_up():
        rows = fetch_json("https://api.coingecko.com/api/v3/search?" + urlencode({"query": name})).get("coins") or []
        wanted = name.casefold()
        found = next((row for row in rows if wanted in (row["id"], row["name"].casefold(), row["symbol"].casefold())), rows[0] if rows else None)
        if not found:
            raise SourceProblem("There is no coin with that name.")
        return found["id"]

    def numbers():
        rows = fetch_json("https://api.coingecko.com/api/v3/coins/markets?" + urlencode({"vs_currency": currency, "ids": coin_id}))
        if not rows:
            raise SourceProblem("There are no prices for that coin.")
        return rows[0]

    coin_id = cached(f"coin:{name.casefold()}", 86400, look_up)
    return cached(f"price:{coin_id}:{currency}", 120, numbers)


def top_coins():
    return cached("coins:top", 3600, lambda: [row["name"] for row in fetch_json(
        "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&per_page=10&page=1")])


def nft_collection(value):
    """An OpenSea collection's name, numbers and picture."""
    text = re.sub(r"^https?://(www\.)?opensea\.io/collection/", "", str(value or "").strip().lower()).split("/")[0].split("?")[0]
    slug = re.sub(r"[^a-z0-9-]+", "-", text).strip("-")
    if not slug:
        raise SourceProblem("Use a collection's name or link from OpenSea.")

    def look_up():
        headers = {"X-API-KEY": os.getenv("SANA_OPENSEA_API_KEY")} if os.getenv("SANA_OPENSEA_API_KEY") else {}
        address = f"https://api.opensea.io/api/v2/collections/{slug}"
        try:
            about = fetch_json(address, headers)
        except SourceProblem as error:
            raise SourceProblem("There is no such collection. Copy its link from OpenSea.") from error if "found" in str(error) or "(400)" in str(error) else error
        return {"slug": slug, "name": about.get("name") or slug, "image": about.get("image_url") or "", "minted": int(about.get("total_supply") or 0),
                **fetch_json(f"{address}/stats", headers)}
    return cached(f"nft:{slug}", 300, look_up)


def nft_events(slug, kind, after):
    """Sales or new listings since a moment (Unix seconds), oldest first."""
    key, = key_for("SANA_OPENSEA_API_KEY")
    answer = fetch_json(f"https://api.opensea.io/api/v2/events/collection/{quote(slug)}?" + urlencode(
        {"event_type": kind, "after": int(after), "limit": 20}), {"X-API-KEY": key})
    entries = []
    for row in answer.get("asset_events") or []:
        nft, payment = row.get("nft") or row.get("asset") or {}, row.get("payment") or {}
        price = int(payment.get("quantity") or 0) / 10 ** int(payment.get("decimals") or 18)
        entries.append({"key": str(row.get("order_hash") or row.get("transaction") or row.get("event_timestamp")) + str(nft.get("identifier")),
                        "at": int(row.get("event_timestamp") or 0), "title": plain(nft.get("name") or f"#{nft.get('identifier', '')}", 200),
                        "link": nft.get("opensea_url") or f"https://opensea.io/collection/{slug}",
                        "image": nft.get("display_image_url") or nft.get("image_url") or "", "price": f"{price:,.4g} {payment.get('symbol', '')}".strip()})
    return sorted(entries, key=lambda row: row["at"])


def big(value):
    """A number short enough for a channel name: 1.2M."""
    value = float(value or 0)
    for size, letter in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(value) >= size:
            return f"{value / size:.2f}{letter}"
    if abs(value) >= 1000 or value == int(value):
        return f"{value:,.0f}"
    return f"{value:,.4g}" if abs(value) < 1 else f"{value:,.2f}"


def outside_count(metric, account, currency="usd"):
    """The number for a counter that follows something outside Discord, as text."""
    def look_up():
        kind, _, part = metric.partition("_")
        if kind == "crypto":
            row = coin(account, currency)
            if part == "change":
                return f"{float(row.get('price_change_percentage_24h') or 0):+.2f}%"
            if part == "rank":
                return f"#{row.get('market_cap_rank') or '?'}"
            value = big(row.get({"price": "current_price", "volume": "total_volume", "cap": "market_cap"}[part]))
            return f"{value} {currency.upper()}"
        if kind == "nft":
            found = nft_collection(account)
            total = found.get("total") or {}
            if part == "floor":
                return f"{big(total.get('floor_price'))} {total.get('floor_price_symbol') or 'ETH'}"
            if part == "volume":
                return f"{big(total.get('volume'))} {total.get('volume_symbol') or 'ETH'}"
            return big({"sales": total.get("sales"), "owners": total.get("num_owners"), "minted": found["minted"]}[part])
        if kind == "youtube":
            key, = key_for("SANA_YOUTUBE_API_KEY")
            channel = find_youtube(account)["id"]
            rows = fetch_json("https://www.googleapis.com/youtube/v3/channels?" + urlencode({"part": "statistics", "id": channel, "key": key})).get("items") or []
            return big(rows[0]["statistics"].get("subscriberCount"))
        if kind == "twitch":
            client_id, secret = key_for("SANA_TWITCH_CLIENT_ID", "SANA_TWITCH_CLIENT_SECRET")
            token = app_token("twitch", "https://id.twitch.tv/oauth2/token", client_id, secret)
            answer = fetch_json("https://api.twitch.tv/helix/channels/followers?" + urlencode({"broadcaster_id": find_twitch(account)["id"]}),
                                {"Client-Id": client_id, "Authorization": f"Bearer {token}"})
            return big(answer["total"])
        if kind == "kick":
            return big(_kick(find_kick(account)["id"]).get("followers_count"))
        if kind == "bluesky":
            return big(fetch_json(f"{BLUESKY}app.bsky.actor.getProfile?actor={quote(find_bluesky(account)['id'])}").get("followersCount"))
        return big(_reddit(f"r/{find_reddit(account)['id']}/about?raw_json=1").get("subscribers"))

    return cached(f"count:{metric}:{account}:{currency}", 600, lambda: _tidy(lambda _nothing: look_up(), None))
