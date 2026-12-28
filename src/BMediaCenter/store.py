# Data kept in /etc/enigma2/bmediacenter: radio favourites and the list of started videos. An update does not touch it.
from json import dump, load
from os import listdir, makedirs, replace
from os.path import exists, isfile, join
from time import time

from .upnp import isRemote

DATADIR = "/etc/enigma2/bmediacenter/"
HISTORY_SIZE = 30
WATCHED = 0.95  # From here on a video counts as seen.


def loadData(name, default):
	try:
		with open(join(DATADIR, name), encoding="utf-8") as f:
			data = load(f)
		return data if isinstance(data, type(default)) else default
	except (OSError, ValueError):
		return default


def saveData(name, data):
	path = join(DATADIR, name)
	try:
		makedirs(DATADIR, exist_ok=True)
		with open(f"{path}.tmp", "w", encoding="utf-8") as f:
			dump(data, f, ensure_ascii=False, indent=1)
		replace(f"{path}.tmp", path)  # A crash while writing never leaves a half file.
		return True
	except (OSError, ValueError) as err:
		print(f"[BMediaCenter] Error: '{path}' not saved: {err}")
		return False


class Favourites:
	"""Radio stations: dictionaries with name, url, logo and uuid."""

	FILE = "radio.json"

	def __init__(self):
		self.stations = [s for s in loadData(self.FILE, []) if isinstance(s, dict) and s.get("url") and s.get("name")]

	def find(self, url):
		return next((index for index, station in enumerate(self.stations) if station["url"] == url), None)

	def add(self, station):
		if self.find(station["url"]) is not None:
			return False
		self.stations.append({key: station.get(key, "") for key in ("name", "url", "logo", "uuid")})
		return self.save()

	def remove(self, url):
		index = self.find(url)
		if index is None:
			return False
		del self.stations[index]
		return self.save()

	def move(self, url, step):
		index = self.find(url)
		if index is None or not 0 <= index + step < len(self.stations):
			return False
		self.stations.insert(index + step, self.stations.pop(index))
		return self.save()

	def save(self):
		return saveData(self.FILE, self.stations)


class History:
	"""Videos that were started but not watched to the end, the latest first."""

	FILE = "history.json"

	def __init__(self):
		self.entries = [e for e in loadData(self.FILE, []) if isinstance(e, dict) and isinstance(e.get("path"), str) and isinstance(e.get("position"), (int, float))]

	def update(self, path, position, length, title=""):  # Seconds. Title: for a file of a media server.
		self.entries = [entry for entry in self.entries if entry["path"] != path]
		if position >= 30 and not (length and position >= length * WATCHED):
			self.entries.insert(0, {"path": path, "position": int(position), "length": int(length or 0), "time": int(time()), **({"title": title} if title else {})})
			del self.entries[HISTORY_SIZE:]

	def remove(self, path):
		self.entries = [entry for entry in self.entries if entry["path"] != path]

	def position(self, path):
		return next((entry["position"] for entry in self.entries if entry["path"] == path), 0)

	def available(self):  # A drive that is not connected at the moment only hides its videos.
		return [entry for entry in self.entries if isRemote(entry["path"]) or exists(entry["path"])]

	def save(self):
		return saveData(self.FILE, self.entries)


def importOldStations(directory, favourites, parse):
	"""Stations the user saved in the folder of the plugin up to version 1.0. Returns the files that were taken over."""
	done = []
	try:
		names = sorted(listdir(directory))
	except OSError:
		return done
	for name in names:
		path = join(directory, name)
		if isfile(path) and name.lower().endswith((".m3u", ".pls")):
			entries = parse(path)
			for entry in entries[:1]:
				station = name.rsplit(".", 1)[0].replace("_", " ").strip()
				favourites.add({"name": station, "url": entry[0]})
				done.append(path)
	return done
