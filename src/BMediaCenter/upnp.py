# UPnP/DLNA client: finds the media servers and reads their folders. No enigma2 imports, everything here blocks and
# is meant to run in a thread.
from concurrent.futures import ThreadPoolExecutor
from re import compile as compileRegex, sub
from socket import AF_INET, IP_MULTICAST_IF, IP_MULTICAST_TTL, IPPROTO_IP, IPPROTO_UDP, SOCK_DGRAM, if_nameindex, inet_aton, inet_ntoa, socket
from struct import pack
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from xml.etree.ElementTree import ParseError, fromstring
from xml.sax.saxutils import escape

FOLDER, MOVIE, MUSIC, PICTURE, UNKNOWN = "folder", "movie", "music", "picture", "unknown"
SERVERS = "upnp://"  # The list of the media servers, the paths of their folders begin with it.


def isRemote(path):
	"""A file or a folder of a media server, not of a drive"""
	return bool(path) and path.startswith((SERVERS, "http://", "https://"))


class UpnpError(Exception):
	"""A server that does not answer or answers with an error."""


class Entry:
	"""A folder or a file of a media server."""

	def __init__(self, kind, entryId, title):
		self.kind = kind
		self.entryId = entryId
		self.title = title
		self.url = ""
		self.cover = ""
		self.artist = ""
		self.album = ""
		self.genre = ""
		self.date = ""
		self.size = 0


class XmlReader:
	"""Reads the XML of the servers, some of them send broken one."""

	MAX_SIZE = 16 * 1024 * 1024
	CONTROL = compileRegex(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
	AMPERSAND = compileRegex(r"&(?!(?:[A-Za-z]+|#[0-9]+|#x[0-9A-Fa-f]+);)")
	ENCODING = compileRegex(rb"""<\?xml[^>]*encoding=["']([A-Za-z0-9._-]+)""")

	def parse(self, data):
		if isinstance(data, bytes):
			match = None if data.startswith(b"\xef\xbb\xbf") else self.ENCODING.match(data.lstrip())  # With a BOM it is UTF-8.
			try:
				text = data.decode(match.group(1).decode() if match else "utf-8", "replace")
			except LookupError:
				text = data.decode("utf-8", "replace")
		else:
			text = data
		if "<!DOCTYPE" in text or "<!ENTITY" in text:  # Not used by UPnP, entities could fill the memory.
			raise UpnpError("unexpected XML")
		text = sub(r"^\s*<\?xml[^>]*\?>", "", text.lstrip("\ufeff")).strip()
		try:
			return fromstring(text)
		except ParseError:
			try:
				return fromstring(self.AMPERSAND.sub("&amp;", self.CONTROL.sub("", text)))
			except ParseError as error:
				raise UpnpError(f"broken XML: {error}") from error

	def name(self, element):
		return element.tag.rpartition("}")[2]  # Without the namespace, not every server uses the right one.

	def elements(self, element, name):
		return [x for x in element if self.name(x) == name]

	def text(self, element, name):
		for child in element:
			if self.name(child) == name and child.text and child.text.strip():
				return child.text.strip()
		return ""

	def find(self, element, name):
		for child in element.iter():
			if self.name(child) == name:
				return child
		return None


class HttpClient:
	TIMEOUT = 15
	AGENT = "Linux UPnP/1.0 DLNADOC/1.50 Enigma2-BMediaCenter"

	def __init__(self):
		self.opener = build_opener(ProxyHandler({}))  # The servers are in the own network, never ask a proxy.

	def fetch(self, url, data=None, headers=None, timeout=TIMEOUT, limit=XmlReader.MAX_SIZE):
		if urlsplit(url).scheme not in ("http", "https"):
			raise UpnpError(f"unsupported address: {url}")
		request = Request(url, data=data, headers={"User-Agent": self.AGENT, **(headers or {})})
		try:
			with self.opener.open(request, timeout=timeout) as response:
				content = response.read(limit + 1)
		except HTTPError as error:  # A SOAP error has the reason in its body.
			with error:
				raise UpnpError(self.errorText(error, error.read(65536))) from error
		except (OSError, ValueError) as error:
			raise UpnpError(str(getattr(error, "reason", error))) from error
		except Exception as error:  # http.client has its own exceptions, for example IncompleteRead.
			raise UpnpError(f"{type(error).__name__}: {error}") from error
		if len(content) > limit:
			raise UpnpError("the answer is too large")
		return content

	def errorText(self, error, body):
		text = f"HTTP {error.code}"
		try:
			root = xml.parse(body)
		except UpnpError:
			return text
		code, description = xml.find(root, "errorCode"), xml.find(root, "errorDescription")
		if code is not None:
			text = f"UPnP {code.text}"
			if description is not None and description.text:
				text = f"{text}: {description.text.strip()}"
		return text


class MediaServer:
	"""One media server with its ContentDirectory service."""

	PAGE = 200  # Entries per request, servers may send less.
	PARALLEL = 4  # Requests at the same time while searching
	PREVIEW = 160 * 120  # Pixels of the smallest picture that is good enough for the preview.
	THUMBNAILS = ("JPEG_TN", "PNG_TN", "_ICO")

	EXTENSIONS = {
		MOVIE: {"3g2", "3gp", "asf", "avi", "divx", "flv", "m2ts", "m4v", "mkv", "mov", "mp4", "mpeg", "mpg", "mts", "ogm", "ogv", "ts", "vob", "webm", "wmv"},
		MUSIC: {"aac", "ac3", "aif", "aiff", "ape", "dsf", "dts", "flac", "m4a", "mka", "mp2", "mp3", "oga", "ogg", "opus", "wav", "wma", "wv"},
		PICTURE: {"bmp", "gif", "jpe", "jpeg", "jpg", "png", "webp"}
	}

	def __init__(self, location):
		self.location = location
		root = xml.parse(http.fetch(location, timeout=6))
		base = xml.text(root, "URLBase") or location
		device, service = self.findService(root)
		if service is None:
			raise UpnpError("no media server")
		self.serviceType = xml.text(service, "serviceType")
		self.controlUrl = urljoin(base, xml.text(service, "controlURL"))
		self.name = xml.text(device, "friendlyName") or urlsplit(location).hostname
		self.udn = xml.text(device, "UDN") or location
		self.searchFields = None

	def findService(self, root):
		for device in root.iter():
			if xml.name(device) == "device":
				for services in xml.elements(device, "serviceList"):
					for service in services:
						if ":ContentDirectory:" in xml.text(service, "serviceType"):
							return device, service
		return None, None

	def call(self, action, arguments=()):
		fields = "".join([f"<{name}>{escape(str(value))}</{name}>" for name, value in arguments])
		body = (
			'<?xml version="1.0" encoding="utf-8"?>\r\n'
			'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
			f'<s:Body><u:{action} xmlns:u="{self.serviceType}">{fields}</u:{action}></s:Body></s:Envelope>'
		)
		headers = {"Content-Type": 'text/xml; charset="utf-8"', "SOAPACTION": f'"{self.serviceType}#{action}"'}
		root = xml.parse(http.fetch(self.controlUrl, body.encode(), headers))
		response = xml.find(root, f"{action}Response")
		if response is None:
			raise UpnpError("unexpected answer")
		return response

	def browse(self, folderId, start=0):
		"""One page of a folder: entries, start of the next page (0: this was the last one)."""
		return self.readPage("Browse", (("ObjectID", folderId), ("BrowseFlag", "BrowseDirectChildren")), start)

	def search(self, folderId, text, start=0):
		"""One page of the entries below the folder whose title contains the text."""
		text = text.replace("\\", "\\\\").replace('"', '\\"')
		return self.readPage("Search", (("ContainerID", folderId), ("SearchCriteria", f'dc:title contains "{text}"')), start)

	def canSearch(self):
		if self.searchFields is None:
			try:
				self.searchFields = {x.strip() for x in xml.text(self.call("GetSearchCapabilities"), "SearchCaps").split(",")}
			except UpnpError:
				self.searchFields = set()
		return bool(self.searchFields & {"*", "dc:title"})

	def readPage(self, action, arguments, start):
		response = self.call(action, (*arguments, ("Filter", "*"), ("StartingIndex", start), ("RequestedCount", self.PAGE), ("SortCriteria", "")))
		result = xml.text(response, "Result")
		root = xml.parse(result) if result else []
		returned, total = [self.number(xml.text(response, x)) for x in ("NumberReturned", "TotalMatches")]
		returned = returned or len(root)
		following = start + returned
		if not returned or (total and following >= total) or (not total and returned < self.PAGE):  # Total 0: the server does not know it.
			following = 0
		return [x for x in [self.readEntry(x) for x in root] if x], following

	def readEntry(self, element):
		name = xml.name(element)
		entryId = element.get("id", "")
		title = xml.text(element, "title") or entryId
		if name == "container":
			entry = Entry(FOLDER, entryId, title)
		elif name == "item":
			entry = Entry(UNKNOWN, entryId, title)
			upnpClass = xml.text(element, "class")
			for key, kind in (("videoItem", MOVIE), ("audioItem", MUSIC), ("imageItem", PICTURE)):
				if key in upnpClass:
					entry.kind = kind
			self.readResource(entry, element)
		else:
			return None
		entry.artist = xml.text(element, "artist") or xml.text(element, "creator")
		entry.album = xml.text(element, "album")
		entry.genre = xml.text(element, "genre")
		entry.date = xml.text(element, "date")[:10]
		cover = xml.text(element, "albumArtURI")
		if cover:
			entry.cover = urljoin(self.controlUrl, cover)
		return entry

	def resources(self, element):
		"""(element, address, type, further information) of each file that can be fetched with HTTP."""
		result = []
		for res in xml.elements(element, "res"):
			url = (res.text or "").strip()
			protocol, _network, mime, extra = (res.get("protocolInfo", "") + ":::").split(":")[:4]
			if url and protocol in ("http-get", "", "*"):
				result.append((res, url, mime.lower(), extra.upper()))
		return result

	def readResource(self, entry, element):
		"""The address of the file. A server may offer converted versions too, the original one is wanted."""
		files, previews = [], []
		for res, url, mime, extra in self.resources(element):
			kind = self.kindOf(mime, url)
			if entry.kind == UNKNOWN:
				entry.kind = kind
			pixels = self.pixels(res.get("resolution", ""))
			isThumbnail = any(x in extra for x in self.THUMBNAILS)
			if kind == PICTURE and (isThumbnail or entry.kind != PICTURE or pixels):
				previews.append(((pixels < self.PREVIEW and not isThumbnail, pixels), url))
			if kind in {entry.kind, UNKNOWN}:
				files.append(((isThumbnail, "DLNA.ORG_CI=1" in extra, -pixels if entry.kind == PICTURE else 0), url, res))
		if files:
			_rank, url, res = min(files, key=lambda x: x[0])
			entry.url = urljoin(self.controlUrl, url)
			entry.size = self.number(res.get("size", ""))
		if previews:
			entry.cover = urljoin(self.controlUrl, min(previews, key=lambda x: x[0])[1])

	def kindOf(self, mime, url):
		for prefix, kind in (("video/", MOVIE), ("audio/", MUSIC), ("image/", PICTURE)):
			if mime.startswith(prefix):
				return kind
		if mime in ("application/ogg", "application/x-ogg"):
			return MUSIC
		extension = urlsplit(url).path.rpartition(".")[2].lower()
		for kind, extensions in self.EXTENSIONS.items():
			if extension in extensions:
				return kind
		return UNKNOWN

	def number(self, text, default=0):
		return int(text) if text.isdecimal() else default

	def pixels(self, text):
		width, _x, height = text.lower().partition("x")
		return self.number(width) * self.number(height)

	def readAll(self, read, maxEntries):
		"""The entries of all pages, read(start) fetches one of them."""
		result, start, more = [], 0, True
		while more and len(result) < maxEntries:
			entries, following = read(start)
			result += entries
			more, start = following > start, following
		return result

	def folder(self, folderId, maxEntries=5000):
		"""All entries of a folder"""
		return self.readAll(lambda start: self.browse(folderId, start), maxEntries)

	def readPart(self, part):
		"""browse() for a (folder, start), with the error as the result."""
		try:
			return part[0], self.browse(*part), None
		except UpnpError as error:
			return part[0], ([], 0), error

	def collect(self, folderId, wanted, maxEntries, parallel=1, cancelled=lambda: False, maxSeconds=60, maxErrors=3):
		"""The wanted files of a folder and of the folders in it, wanted(entry) decides. In order only without parallel."""
		result, seen, waiting = [], {folderId}, [(folderId, 0)]
		end = monotonic() + maxSeconds
		with ThreadPoolExecutor(parallel) as pool:
			while waiting and maxErrors > 0 and len(result) < maxEntries and monotonic() < end and not cancelled():
				parts, waiting = waiting[:parallel], waiting[parallel:]
				added = []
				for current, (entries, following), error in pool.map(self.readPart, parts):
					if error:  # One broken folder does not hide the others.
						maxErrors -= 1
						if not result and (current == folderId or maxErrors <= 0):
							raise error
					result += [x for x in entries if wanted(x)]
					folders = [x.entryId for x in entries if x.kind == FOLDER and x.entryId not in seen]
					seen.update(folders)
					added += [(x, 0) for x in folders]
					if following:
						added.append((current, following))
				waiting = added + waiting
		return result[:maxEntries]

	def find(self, folderId, kinds, words, maxEntries, cancelled=lambda: False):
		"""The files below the folder whose title contains all the words."""
		def wanted(entry):
			title = entry.title.casefold()
			return bool(entry.url) and entry.kind in kinds and all(x.casefold() in title for x in words)

		if words and self.canSearch():
			longest = max(words, key=len)  # Not every server can search for several words.
			try:
				return [x for x in self.readAll(lambda start: self.search(folderId, longest, start), 5 * maxEntries) if wanted(x)][:maxEntries]
			except UpnpError as error:  # Some servers only search in the root folder.
				print(f"[BMediaCenter] {self.name}: search failed, reading the folders: {error}")
		return self.collect(folderId, wanted, maxEntries, self.PARALLEL if words else 1, cancelled)


class Discovery:
	"""Asks the network for media servers (SSDP)."""

	GROUP, PORT = "239.255.255.250", 1900
	TARGETS = ("urn:schemas-upnp-org:device:MediaServer:1", "urn:schemas-upnp-org:service:ContentDirectory:1")
	SECONDS = 4
	TRIES = 2  # UDP can get lost.
	SIOCGIFADDR = 0x8915

	def addresses(self):
		"""The own IPv4 addresses, a box can have LAN and WLAN."""
		result = []
		try:
			from fcntl import ioctl  # Only there on Linux.
			with socket(AF_INET, SOCK_DGRAM) as sock:
				for _index, name in if_nameindex():
					try:
						address = inet_ntoa(ioctl(sock.fileno(), self.SIOCGIFADDR, pack("256s", name.encode()[:15]))[20:24])
					except OSError:  # an interface without an address
						continue
					if not address.startswith("127."):
						result.append(address)
		except (ImportError, OSError):
			pass
		return result or [""]

	def message(self, target):
		return f'M-SEARCH * HTTP/1.1\r\nHOST: {self.GROUP}:{self.PORT}\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: {target}\r\n\r\n'.encode()

	def openSockets(self):
		result = []
		for address in self.addresses():
			sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
			try:
				sock.setsockopt(IPPROTO_IP, IP_MULTICAST_TTL, 2)
				if address:
					sock.setsockopt(IPPROTO_IP, IP_MULTICAST_IF, inet_aton(address))
				sock.bind((address, 0))
				sock.settimeout(0.1)
				result.append(sock)
			except OSError:
				sock.close()
		return result

	def send(self, sockets):
		for sock in sockets:
			for target in self.TARGETS:
				try:
					sock.sendto(self.message(target), (self.GROUP, self.PORT))
				except OSError:  # for example no route
					pass

	def location(self, data):
		for line in data.decode("utf-8", "replace").splitlines():
			name, _colon, value = line.partition(":")
			if name.strip().upper() == "LOCATION":
				return value.strip()
		return ""

	def receive(self, sockets):
		result = []
		for sock in sockets:
			try:
				result.append(self.location(sock.recvfrom(8192)[0]))
			except OSError:  # timeout
				pass
		return [x for x in result if x]

	def run(self, found):
		"""Calls found(server) for each server."""
		locations, known, servers = [], set(), set()
		sockets = self.openSockets()
		try:
			start, sent = monotonic(), 0
			while locations or (sockets and monotonic() - start < self.SECONDS):
				if sent < self.TRIES and monotonic() - start >= sent:
					self.send(sockets)
					sent += 1
				for location in self.receive(sockets):
					if location not in known:
						known.add(location)
						locations.append(location)
				if locations:
					self.load(locations.pop(0), servers, found)
		finally:
			for sock in sockets:
				sock.close()
		return len(servers)

	def load(self, location, servers, found):
		try:
			server = MediaServer(location)
		except UpnpError as error:
			print(f"[BMediaCenter] {location}: {error}")
			return
		if server.udn not in servers:  # The same one can answer on several networks.
			servers.add(server.udn)
			found(server)


xml = XmlReader()
http = HttpClient()
discovery = Discovery()
