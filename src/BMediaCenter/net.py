# Requests to the Internet. All functions block and are called in a thread (see background() in common.py).
from os.path import join
from re import IGNORECASE, search as research, sub
from unicodedata import combining, normalize as uninormalize

from requests import RequestException, get

from . import __version__

HEADERS = {"User-Agent": f"BMediaCenter/{__version__}"}
TIMEOUT = 10
MAX_PICTURE = 8 * 1024 * 1024
RADIO_SERVERS = ("all.api.radio-browser.info", "de1.api.radio-browser.info", "de2.api.radio-browser.info", "fi1.api.radio-browser.info")
RADIO_LIMIT = 300
TMDB_KEY = bytes.fromhex("6434326536623832306131353431636336396365373839363731666562613339").decode()
PICTURE_TYPES = ((b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF8", "gif"), (b"BM", "bmp"))


def getJson(url, params=None):
	"""None: not reachable or no valid answer."""
	try:
		response = get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
		if response.status_code == 404:  # The services answer so if they do not know a title.
			return {}
		response.raise_for_status()
		return response.json()
	except (RequestException, ValueError) as err:
		print(f"[BMediaCenter] Error: request to '{url}' failed: {type(err).__name__}")
		return None


def pictureType(data):
	for magic, extension in PICTURE_TYPES:
		if data.startswith(magic):
			return extension
	return "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def loadPicture(url, directory, name, maxSize=MAX_PICTURE):
	"""Saves the picture and returns its path. The extension follows the content, not the address."""
	if not url or not url.startswith(("http://", "https://")):
		return None
	try:
		data = bytearray()
		with get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as response:
			response.raise_for_status()
			for chunk in response.iter_content(65536):
				data += chunk
				if len(data) > maxSize:
					return None
		extension = pictureType(data)
		if not extension:
			return None
		path = join(directory, f"{name}.{extension}")
		with open(path, "wb") as f:
			f.write(data)
		return path
	except (RequestException, OSError) as err:
		print(f"[BMediaCenter] Error: picture not loaded: {type(err).__name__}")
		return None


def simplify(text):
	"""For comparing titles: no accents, no additions like (Live) or feat., no punctuation."""
	text = "".join(char for char in uninormalize("NFKD", text or "") if not combining(char)).casefold()
	text = sub(r"[\(\[].*?[\)\]]", " ", text)
	text = sub(r"\b(feat|featuring|ft)\b.*", " ", text)
	return " ".join(sub(r"[^\w]+", " ", text).split())


def sameTitle(wanted, found):
	wanted, found = simplify(wanted), simplify(found)
	return bool(wanted) and wanted == found


def sameArtist(wanted, found):
	wanted, found = f" {simplify(wanted)} ", f" {simplify(found)} "
	return bool(wanted.strip()) and bool(found.strip()) and (wanted in found or found in wanted)


# Music

def itunesCover(artist, title):
	data = getJson("https://itunes.apple.com/search", {"term": f"{artist} {title}", "media": "music", "entity": "song", "limit": 15})
	for item in (data or {}).get("results") or []:
		if item.get("artworkUrl100") and sameArtist(artist, item.get("artistName")) and sameTitle(title, item.get("trackName")):
			return item["artworkUrl100"].replace("100x100bb", "600x600bb")
	return None


def deezerCover(artist, title):
	data = getJson("https://api.deezer.com/search", {"q": f'artist:"{artist}" track:"{title}"', "limit": 10})
	for item in (data or {}).get("data") or []:
		cover = (item.get("album") or {}).get("cover_xl")
		if cover and sameArtist(artist, (item.get("artist") or {}).get("name")) and sameTitle(title, item.get("title")):
			return cover
	return None


def findCover(artist, title):
	"""Address of the cover or None. Only takes a hit with the same artist and title."""
	if not simplify(artist) or not simplify(title):
		return None
	return itunesCover(artist, title) or deezerCover(artist, title)


def lyricsOf(item):
	return item.get("plainLyrics") or "", item.get("syncedLyrics") or ""


def bestLyrics(hits, duration):
	"""Times only fit if the recording has the same length."""
	def difference(item):
		return abs((item.get("duration") or 0) - duration)

	fitting = [item for item in hits if duration and difference(item) <= 3]
	if fitting:
		return lyricsOf(min(fitting, key=lambda item: (not item.get("syncedLyrics"), difference(item))))
	return hits[0].get("plainLyrics") or "", ""


def findLyrics(artist, title, album="", duration=0):
	"""(text, text with times), both may be empty. None if the service did not answer."""
	if not simplify(artist) or not simplify(title):
		return "", ""
	params = {"artist_name": artist, "track_name": title}
	if album and duration:  # With both the service looks for exactly this recording.
		data = getJson("https://lrclib.net/api/get", {**params, "album_name": album, "duration": int(duration)})
		if data and any(lyricsOf(data)):
			return lyricsOf(data)
	data = getJson("https://lrclib.net/api/search", params)
	if data is None:
		return None
	hits = [item for item in data if any(lyricsOf(item)) and sameArtist(artist, item.get("artistName")) and sameTitle(title, item.get("trackName"))]
	return bestLyrics(hits, duration) if hits else ("", "")


# Web radio

def radioRequest(path, params=None):
	for server in RADIO_SERVERS:
		data = getJson(f"https://{server}/json/{path}", params)
		if isinstance(data, (list, dict)):
			return data
	return None


def toStation(item):
	url = item.get("url_resolved") or item.get("url") or ""
	name = " ".join((item.get("name") or "").split())
	if not name or not url.startswith(("http://", "https://")):
		return None
	details = [item.get("countrycode") or "", item.get("codec") or "", f"{item['bitrate']} kbit/s" if item.get("bitrate") else ""]
	return {"name": name, "url": url, "logo": item.get("favicon") or "", "uuid": item.get("stationuuid") or "", "details": ", ".join(x for x in details if x and x != "UNKNOWN")}


def findStations(**params):
	"""Known parameters: name, tag, countrycode. None if no server answered."""
	data = radioRequest("stations/search", {**params, "hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": RADIO_LIMIT})
	if data is None:
		return None
	stations, known = [], set()
	for station in filter(None, (toStation(item) for item in data)):
		if station["url"] not in known:
			known.add(station["url"])
			stations.append(station)
	return stations


def radioGenres():
	data = radioRequest("tags", {"order": "stationcount", "reverse": "true", "hidebroken": "true", "limit": 200})
	return data if data is None else sorted((item["name"], item["stationcount"]) for item in data if item.get("name"))


def radioCountries():
	data = radioRequest("countries", {"hidebroken": "true"})
	return data if data is None else sorted((item["name"], item["iso_3166_1"], item["stationcount"]) for item in data if item.get("name") and item.get("iso_3166_1"))


def radioClick(uuid):  # The service asks for it: the order by popularity comes from these calls.
	if uuid:
		radioRequest(f"url/{uuid}")


# Movies and series

TITLE_CUT = r"[\._\-\+ \(\[](x26[45]|h\.?26[45]|avc|hevc|xvid|divx|\d{3,4}[pi]|uhd|hdr10|web-?dl|web-?rip|web-?hd|hdtv(rip)?|dvd(rip|scr|r\d?)|bd-?rip|blu-?ray|hdrip|remux|ac3d?|e-?ac3|dts|dd\+?[25]\.?1|aac)(?=$|[\._\-\+ \)\]])"
LANGUAGE_CUT = r"[\._](german|deutsch|dubbed|dl|uncut|unrated|repack|retail|internal)(?=$|[\._\-])"  # Also words of titles: only in names with dots.


def cleanTitle(name):
	"""("Title", year or "", season, episode) from the name of a file without its extension."""
	name = sub(r"^\d{8} \d{4} - .*? - ", "", name)  # Recordings: date, channel, title.
	season = episode = 0
	match = research(r"[\._\- ]s(\d{1,2})[\._\- ]?e(\d{1,3})", name, IGNORECASE)
	if match:
		season, episode = int(match.group(1)), int(match.group(2))
		name = name[:match.start()]
	match = research(TITLE_CUT, name, IGNORECASE)
	if match and match.start() > 0:
		name = name[:match.start()]
	year = ""
	match = research(r"[\._\- \(\[]((?:19|20)\d\d)(?=$|[\._\- \)\]])", name)
	if match and match.start() > 0:
		year, name = match.group(1), name[:match.start()]
	if " " not in name:
		match = research(LANGUAGE_CUT, name, IGNORECASE)
		if match and match.start() > 0:
			name = name[:match.start()]
	return " ".join(sub(r"[\._\+]|\s-|-\s|[\(\[\)\]]", " ", name).split()), year, season, episode


def tmdbRequest(path, params):
	return getJson(f"https://api.themoviedb.org/3/{path}", {**params, "api_key": TMDB_KEY})


def tmdbSearch(title, year="", series=False, lang="en"):
	"""List of movies and series, None if the service did not answer."""
	data = tmdbRequest("search/multi", {"query": title, "language": lang})
	if data is None:
		return None
	hits = []
	for item in data.get("results") or []:
		media = item.get("media_type")
		name = item.get("title") or item.get("name")
		if media in ("movie", "tv") and item.get("id") and name:
			date = item.get("release_date") or item.get("first_air_date") or ""
			hits.append({"id": item["id"], "media": media, "title": name, "original": item.get("original_title") or item.get("original_name") or "", "year": date[:4], "poster": item.get("poster_path") or "", "overview": item.get("overview") or ""})
	return sorted(hits, key=lambda hit: ((hit["media"] == "tv") != series, bool(year) and hit["year"] != year))  # Stable: keeps the order of the service.


def tmdbSure(hits, title, year="", series=False):
	"""The one hit that can be taken without asking, otherwise None."""
	sure = [hit for hit in hits or [] if (hit["media"] == "tv") == series and (sameTitle(title, hit["title"]) or sameTitle(title, hit["original"]))]
	if year and not series:
		sure = [hit for hit in sure if hit["year"] == year]
	return sure[0] if len(sure) == 1 else None


def tmdbDetails(hit, lang="en"):
	data = tmdbRequest(f"{hit['media']}/{hit['id']}", {"language": lang}) or {}
	runtime = data.get("runtime") or (data.get("episode_run_time") or [0])[0]
	return {**hit, "overview": data.get("overview") or hit["overview"], "genres": [genre["name"] for genre in data.get("genres") or [] if genre.get("name")], "runtime": int(runtime or 0), "date": data.get("release_date") or data.get("first_air_date") or hit["year"], "rating": round(data.get("vote_average") or 0, 1)}


def tmdbPoster(hit, size, directory, name):
	return loadPicture(f"https://image.tmdb.org/t/p/{size}{hit['poster']}", directory, name) if hit["poster"] else None
