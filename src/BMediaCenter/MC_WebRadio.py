from os import remove
from os.path import join

from Components.ActionMap import HelpableActionMap
from Components.config import config
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Screens.MessageBox import MessageBox
from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import PLUGINPATH, _
from .common import ListBase, background, choose
from .MC_AudioPlayer import PlayerScreen
from .net import findStations, radioCountries, radioGenres
from .playqueue import Entry
from .store import Favourites, importOldStations
from .tags import parsePlaylist

OLD_STATIONS = join(PLUGINPATH, "radio")  # Up to version 1.0


def ownCountry():
	country = config.plugins.mc_radio.country.value
	if not country:
		try:
			country = config.osd.language.value.partition("_")[2]
		except (AttributeError, KeyError):
			pass
	return country.upper()


class RadioList(ListBase):
	def iconName(self, data):
		return "music" if data[0] == "station" else "directory"


class MC_WebRadio(PlayerScreen):
	def __init__(self, session):
		PlayerScreen.__init__(self, session, _("Web Radio"), radio=True)
		self.favourites = Favourites()
		self.importStations()
		self["filelist"] = RadioList()
		self["currentfolder"] = Label()
		self["key_green"].setText(_("Search"))
		self["key_blue"].setText(_("Settings"))
		self["key_info"] = StaticText(_("Lyrics"))
		self["key_menu"] = StaticText(_("Menu"))
		self.levels = []  # (title, entries, selected line)
		self.loading = 0
		stations = self["filelist"]
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Play the station or open the list")),
			"cancel": (self.keyCancel, _("Back or close the web radio")),
			"up": (stations.moveUp, _("Move up")),
			"down": (stations.moveDown, _("Move down")),
			"left": (stations.pageUp, _("One page up")),
			"right": (stations.pageDown, _("One page down")),
			"menu": (self.keyMenu, _("Open the menu")),
			"red": (self.keyFavourite, _("Add the station to the favourites or remove it")),
			"green": (self.keySearch, _("Search for a station")),
			"blue": (self.openSettings, _("Open the settings"))
		}, prio=-1)
		stations.onSelectionChanged.append(self.showKeys)
		self.onLayoutFinish.append(self.showMain)

	def importStations(self):
		for path in importOldStations(OLD_STATIONS, self.favourites, parsePlaylist):
			try:
				remove(path)
			except OSError as err:
				print(f"[BMediaCenter] Error: '{path}' not deleted: {err}")

	# Lists

	def showMain(self):
		self.levels = []
		country = ownCountry()
		entries = [(("favourites",), _("Favourites"))]
		if country:
			entries.append((("country", country), f"{_('Popular stations')} ({country})"))
		entries += [
			(("popular",), _("Popular stations worldwide")),
			(("genres",), _("Genres")),
			(("countries",), _("Countries")),
			(("search",), _("Search"))
		]
		self.showLevel(_("Web Radio"), entries)
		if self.favourites.stations:
			self.showFavourites()

	def showLevel(self, title, entries, index=0):
		if self.levels:
			self.levels[-1][2] = self["filelist"].getSelectedIndex()
		self.levels.append([title, entries, index])
		self.showCurrent()

	def showCurrent(self):
		title, entries, index = self.levels[-1]
		self["filelist"].setEntries(entries, index)
		self["currentfolder"].setText(title)
		self.showKeys()

	def showKeys(self):
		data = self["filelist"].getData()
		text = ""
		if data and data[0] == "station":
			text = _("Add to favourites") if self.favourites.find(data[1]["url"]) is None else _("Remove from favourites")
		self["key_red"].setText(text)

	def stationEntries(self, stations):
		return [(("station", station), f"{station['name']}  ({station['details']})" if station.get("details") else station["name"]) for station in stations]

	def showFavourites(self):
		self.showLevel(_("Favourites"), self.stationEntries(self.favourites.stations))

	def load(self, title, function, convert, **params):
		self.loading += 1
		number = self.loading
		self["currentfolder"].setText(_("Please wait..."))

		def loaded(result):
			if number != self.loading:  # Another list was opened in the meantime.
				return
			if result:
				self.showLevel(title, convert(result))
				return
			self["currentfolder"].setText(self.levels[-1][0])
			self.session.open(MessageBox, _("radio-browser.info does not answer.") if result is None else _("Nothing found."), MessageBox.TYPE_INFO, timeout=5)

		background(self, function, loaded, **params)

	# Keys

	def keyOk(self):
		data = self["filelist"].getData()
		if not data:
			return
		kind = data[0]
		if kind == "station":
			self.playStation(data[1])
		elif kind == "favourites":
			self.showFavourites()
		elif kind == "country":
			self.load(f"{_('Popular stations')} ({data[1]})", findStations, self.stationEntries, countrycode=data[1])
		elif kind == "popular":
			self.load(_("Popular stations worldwide"), findStations, self.stationEntries)
		elif kind == "genre":
			self.load(data[1], findStations, self.stationEntries, tag=data[1], tagExact="true")
		elif kind == "genres":
			self.load(_("Genres"), radioGenres, lambda genres: [(("genre", name), f"{name}  ({count})") for name, count in genres])
		elif kind == "countries":
			self.load(_("Countries"), radioCountries, lambda countries: [(("country", code), f"{name}  ({count})") for name, code, count in countries])
		elif kind == "search":
			self.keySearch()

	def playStation(self, station):
		current = self.engine.queue.current
		if current and current.path == station["url"] and self.engine.state != "stop":
			self.engine.stop()
			return
		stations = [data[1] for data in self["filelist"].allData()]
		self.engine.playEntries([Entry(item["url"], item["name"], item.get("logo", ""), item.get("uuid", "")) for item in stations], stations.index(station))

	def keyPlayPause(self):
		if self.engine.state != "stop":  # A live stream has no pause.
			self.engine.stop()
		elif self.engine.queue.current:
			self.engine.play()
		else:
			self.keyOk()

	def keyCancel(self):
		self.loading += 1
		if len(self.levels) > 1:
			self.levels.pop()
			self.showCurrent()
		else:
			self.close()

	def keySearch(self):
		self.session.openWithCallback(self.search, VirtualKeyBoard, title=_("Search for a station"), text="")

	def search(self, text):
		text = (text or "").strip()
		if text:
			self.load(f"{_('Search')}: {text}", findStations, self.stationEntries, name=text)

	def inFavourites(self):
		return self.levels[-1][0] == _("Favourites")

	def keyFavourite(self):
		data = self["filelist"].getData()
		if not data or data[0] != "station":
			return
		if self.favourites.find(data[1]["url"]) is None:
			self.favourites.add(data[1])
		else:
			self.favourites.remove(data[1]["url"])
		self.refreshFavourites()

	def refreshFavourites(self, index=None):
		if self.inFavourites():
			self.levels[-1][1] = self.stationEntries(self.favourites.stations)
			self.levels[-1][2] = self["filelist"].getSelectedIndex() if index is None else index
			self.showCurrent()
		else:
			self.showKeys()

	def keyMenu(self):
		data = self["filelist"].getData()
		options = []
		if data and data[0] == "station":
			known = self.favourites.find(data[1]["url"]) is not None
			options.append((_("Remove from favourites") if known else _("Add to favourites"), self.keyFavourite))
			if self.inFavourites():
				options.append((_("Move up"), self.move, data[1]["url"], -1))
				options.append((_("Move down"), self.move, data[1]["url"], 1))
		if data and data[0] == "country":
			options.append((_("Use as own country"), self.setCountry, data[1]))
		options.append((_("Add the address of a station"), self.keyAddress))
		options.append((_("Settings"), self.openSettings))
		choose(self, _("Menu"), options)

	def move(self, url, step):
		if self.favourites.move(url, step):
			self.refreshFavourites(self.favourites.find(url))

	def setCountry(self, code):
		config.plugins.mc_radio.country.value = code
		config.plugins.mc_radio.country.save()
		self.showMain()

	def keyAddress(self):
		self.session.openWithCallback(self.addressEntered, VirtualKeyBoard, title=_("Address of the station"), text="http://")

	def addressEntered(self, url):
		url = (url or "").strip()
		if url.startswith(("http://", "https://")) and len(url) > 10:
			self.session.openWithCallback(lambda name: self.addAddress(url, name), VirtualKeyBoard, title=_("Name of the station"), text="")

	def addAddress(self, url, name):
		if name and name.strip():
			self.favourites.add({"name": name.strip(), "url": url})
			self.refreshFavourites()
