from datetime import datetime
from os.path import basename, dirname, isdir, isfile, join, normpath, splitext

from enigma import eTimer

from Components.ActionMap import HelpableActionMap
from Components.config import config
from Components.Label import Label
from Components.Language import language
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Components.Sources.ServiceEvent import ServiceEvent
from Components.Sources.StaticText import StaticText
from Screens.HelpMenu import HelpableScreen
from Screens.InfoBar import MoviePlayer as CoreMoviePlayer
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard

from . import _, ngettext
from .common import DISC, IMAGES, TMPDIR, VIDEO, MediaList, PictureBox, TileLoader, background, choose, deleteFile, findFiles, nameOf, serviceReference, titleOf
from .net import cleanTitle, tmdbDetails, tmdbPoster, tmdbSearch, tmdbSure
from .servers import network
from .store import History
from .upnp import MOVIE, isRemote

try:
	from Tools.EITFile import EITFile
except ImportError:  # OpenViX: the information is saved as text.
	EITFile = None

COVERS = (".jpg", ".png", ".jpeg", ".webp")


def coverOf(path):
	"""Cover of a video or of a folder"""
	if isRemote(path):
		return network.cover(path) or None
	if isdir(path):
		names = [join(path, name) for name in ("folder.jpg", "poster.jpg", "cover.jpg", "folder.png", "poster.png")]
	else:
		base = splitext(path)[0]
		names = [base + extension for extension in COVERS] + [join(dirname(path), name) for name in ("folder.jpg", "poster.jpg", "folder.png")]
	return next((name for name in names if isfile(name)), None)


def ownCover(path):
	return any(isfile(splitext(path)[0] + extension) for extension in COVERS)


def discOf(path):
	"""The folder of a DVD, also if the folder VIDEO_TS itself is given"""
	path = normpath(path)
	if basename(path).upper() == "VIDEO_TS":
		return dirname(path)
	return path if isdir(join(path, "VIDEO_TS")) else None


def currentLanguage():
	return (language.getLanguage() or "en")[:2]


def timeText(seconds):
	return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def loadInformation(path, hit, withText=True):
	"""Runs in a thread: details and cover of the video, saved next to it."""
	base = splitext(path)[0]
	details = tmdbDetails(hit, currentLanguage())
	if not ownCover(path):
		tmdbPoster(details, config.plugins.mc_vp.themoviedb_coversize.value, dirname(path), basename(base))
	if withText and not any(isfile(base + extension) for extension in (".eit", ".txt")):
		saveInformation(path, details)
	return details


def saveInformation(path, details):
	base = splitext(path)[0]
	text = "\n".join(filter(None, (details["overview"], "", ", ".join(details.get("genres") or []), details.get("date"))))
	try:
		if EITFile and not path.lower().endswith(".ts"):  # A recording has its own information.
			EITFile(f"{base}.eit", "DEU" if currentLanguage() == "de" else "ENG", 0, datetime.now(), details.get("runtime", 0) * 60, details["title"], "", text).save()
		else:
			with open(f"{base}.txt", "w", encoding="utf-8") as f:
				f.write(f"{text}\n")
		return True
	except Exception as err:  # Whatever goes wrong while writing: the player must go on.
		print(f"[BMediaCenter] Error: information for '{path}' not saved: {err}")
		return False


class MoviePlayer(CoreMoviePlayer):  # The name selects the skin and the summary of the movie player of enigma2.
	def __init__(self, session, service, position=0, playNext=None, history=None):
		CoreMoviePlayer.__init__(self, session, service)
		self.fromMovieSelection = False
		self.startPosition = position
		self.playNext = playNext
		self.history = history
		if history and history.position(service.getPath()):
			self.ENABLE_RESUME_SUPPORT = False  # Already asked, enigma2 must not ask again.
		if position:
			self.startTimer = eTimer()
			self.startTimer.callback.append(self.goToStart)
			self.startTimer.start(1500, True)
		self.tries = 0
		self.historyTimer = eTimer()
		self.historyTimer.callback.append(self.remember)
		self.historyTimer.start(10000)  # enigma2 closes the player in several ways, the position is known in all of them.
		self.onClose.append(self.stopTimers)

	def stopTimers(self):
		self.historyTimer.stop()
		if self.startPosition:
			self.startTimer.stop()

	def getSeekable(self):
		service = self.session.nav.getCurrentService()
		return service and service.seek()

	def goToStart(self):
		seekable = self.getSeekable()
		length = seekable and seekable.getLength()
		self.tries += 1
		if length and not length[0] and length[1] > 0:
			seekable.seekTo(self.startPosition * 90000)
		elif self.tries < 10:
			self.startTimer.start(1000, True)

	def remember(self, finished=False):
		path = self.cur_service.getPath() if self.cur_service else ""
		if not self.history or not (path.startswith("/") or isRemote(path)):
			return
		if finished:
			self.history.remove(path)
			return
		seekable = self.getSeekable()
		position = seekable and seekable.getPlayPosition()
		length = seekable and seekable.getLength()
		if position and not position[0] and position[1] > 0:
			self.history.update(path, position[1] // 90000, length[1] // 90000 if length and not length[0] else 0, titleOf(path) if isRemote(path) else "")

	def leavePlayer(self):
		self.remember()
		self.close()

	def doEofInternal(self, playing):
		if not self.execing or not playing:
			return
		self.remember(True)
		service = self.playNext and self.playNext()
		if service:
			self.cur_service = service
			self.session.nav.stopService()
			self.session.nav.playService(service)
			self.showAfterSeek()
		else:
			self.close()


class MC_VideoPlayer(Screen, HelpableScreen):
	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("Video Player"))
		self["header"] = StaticText(_("Video Player"))
		self.history = History()
		for entry in self.history.entries:
			if isRemote(entry["path"]):
				network.addFile(entry["path"], entry.get("title", ""), MOVIE)
		self["filelist"] = MediaList(config.plugins.mc_vp.lastDir.value, VIDEO, config.plugins.mc_vp_sortmode.value, self)
		self["currentfolder"] = Label()
		self["cover"] = PictureBox()
		self["resume"] = Label()
		self["Service"] = ServiceEvent()
		for key, text in (("red", _("Delete")), ("green", _("Covers")), ("yellow", _("Information")), ("blue", _("Settings")), ("menu", _("Menu"))):
			self[f"key_{key}"] = StaticText(text)
		self.playing = None
		self.timer = eTimer()
		self.timer.callback.append(self.showDetails)
		filelist = self["filelist"]
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Play the video or open the folder")),
			"playpause": (self.keyOk, _("Play the video or open the folder")),
			"cancel": (self.keyCancel, _("Close the video player")),
			"up": (filelist.moveUp, _("Move up")),
			"down": (filelist.moveDown, _("Move down")),
			"left": (filelist.pageUp, _("One page up")),
			"right": (filelist.pageDown, _("One page down")),
			"menu": (self.keyMenu, _("Open the menu")),
			"red": (self.keyDelete, _("Delete the video")),
			"green": (self.keyPosters, _("Show the videos of the folder with their covers")),
			"yellow": (self.keyInformation, _("Search information and cover on the Internet")),
			"info": (self.keyInformation, _("Search information and cover on the Internet")),
			"blue": (self.keySettings, _("Open the settings"))
		}, prio=-1)
		filelist.onSelectionChanged.append(self.selectionChanged)
		self.onLayoutFinish.append(self.showFolder)
		self.onClose.append(self.finished)

	def finished(self):
		self.timer.stop()
		self["filelist"].saveDirectory(config.plugins.mc_vp.lastDir)

	def showFolder(self):
		self["currentfolder"].setText(self["filelist"].location())
		self.selectionChanged()

	def selectionChanged(self):
		self.timer.start(400, True)

	def showDetails(self):
		filelist = self["filelist"]
		path = filelist.getPath()
		video = bool(path) and not filelist.isDirectory()
		self["cover"].showFile(coverOf(path) if path and not filelist.isParent() else None)
		self["Service"].newService(serviceReference(path) if video and not isRemote(path) else None)
		position = self.history.position(path) if video and config.plugins.mc_vp.history.value else 0
		self["resume"].setText(_("Watched up to %s") % timeText(position) if position else "")

	# Playback

	def keyOk(self):
		filelist = self["filelist"]
		path = filelist.getPath()
		if filelist.isDirectory():
			disc = None if filelist.isParent() or isRemote(path) or config.plugins.mc_vp.dvd.value != "dvd" else discOf(path)
			if disc:
				self.playDisc(disc)
			else:
				filelist.descend()
				self.showFolder()
		elif path:
			self.start(path)

	def start(self, path):
		position = self.history.position(path) if config.plugins.mc_vp.history.value else 0
		if position:
			choose(self, _("Watched up to %s") % timeText(position), [(_("Continue watching"), self.play, path, position), (_("Start from the beginning"), self.play, path)])
		else:
			self.play(path)

	def play(self, path, position=0):
		if splitext(path)[1].lower() in DISC and config.plugins.mc_vp.dvd.value == "dvd":
			self.playDisc(path)
			return
		self.playing = path
		self.session.openWithCallback(self.played, MoviePlayer, serviceReference(path), position, self.nextVideo, self.history if config.plugins.mc_vp.history.value else None)

	def playDisc(self, path):
		from Screens.DVD import DVDPlayer
		self.session.openWithCallback(lambda *_args: self.showFolder(), DVDPlayer, dvd_filelist=[path])

	def nextVideo(self):
		if not config.plugins.mc_vp.continuous.value:
			return None
		files = [path for path in self["filelist"].files() if splitext(path)[1].lower() not in DISC]
		if self.playing not in files or files[-1] == self.playing:
			return None
		self.playing = files[files.index(self.playing) + 1]
		return serviceReference(self.playing)

	def played(self, *_args):
		if self.history.entries or config.plugins.mc_vp.history.value:
			self.history.save()
		self["filelist"].selectPath(self.playing)
		self.showFolder()

	def continueWatching(self):
		options = [(f"{nameOf(entry['path'])}  ({timeText(entry['position'])}{' / ' + timeText(entry['length']) if entry.get('length') else ''})", self.play, entry["path"], entry["position"]) for entry in self.history.available()]
		if options:
			choose(self, _("Continue watching"), options)
		else:
			self.session.open(MessageBox, _("There is no video that was started."), MessageBox.TYPE_INFO, timeout=4)

	# Other keys

	def keyCancel(self):
		if self["filelist"].found is not None:
			self["filelist"].changeDirectory(self["filelist"].directory)
			self.showFolder()
		else:
			self.close()

	def selectedVideo(self):
		return None if self["filelist"].isDirectory() else self["filelist"].getPath()

	def keyMenu(self):
		filelist = self["filelist"]
		path = self.selectedVideo()
		options = []
		if config.plugins.mc_vp.history.value:
			options.append((_("Continue watching"), self.continueWatching))
			position = self.history.position(path) if path else 0
			if position:
				options.append((_("Continue this video at %s") % timeText(position), self.play, path, position))
		if filelist.canSearch():
			options.append((_("Search in this folder"), self.keySearch))
		if filelist.files() and not isRemote(filelist.directory):
			options.append((_("Search covers for all videos of the folder"), self.askCovers))
		if path and not isRemote(path):
			options.append((_("Delete"), self.keyDelete))
		options.append((_("Settings"), self.keySettings))
		choose(self, _("Menu"), options)

	def keySearch(self):
		self.session.openWithCallback(self.search, VirtualKeyBoard, title=_("Search for a video"), text="")

	def search(self, text):
		if text and text.strip():
			self["currentfolder"].setText(_("Please wait..."))
			background(self, findFiles, self.searched, self["filelist"].directory, VIDEO, text)

	def searched(self, files):
		if files:
			self["filelist"].showFound(files)
		self.showFolder()
		if not files:
			self.session.open(MessageBox, _("Nothing found."), MessageBox.TYPE_INFO, timeout=4)

	def keyDelete(self):
		path = self.selectedVideo()
		if isRemote(path):
			self.session.open(MessageBox, _("Files of a media server cannot be deleted."), MessageBox.TYPE_INFO, timeout=4)
		elif path:
			self.session.openWithCallback(lambda answer: answer and self.delete(path), MessageBox, f"{_('Do you really want to delete this file?')}\n{path}", MessageBox.TYPE_YESNO, default=False)

	def delete(self, path):
		error = deleteFile(path)
		if error:
			self.session.open(MessageBox, f"{_('The file was not deleted.')}\n{error}", MessageBox.TYPE_ERROR)
			return
		if self.history.position(path):
			self.history.remove(path)
			self.history.save()
		self["filelist"].refresh()
		self.showFolder()

	def keySettings(self):
		from .MC_Settings import MC_Setup
		self.session.openWithCallback(self.settingsClosed, MC_Setup, "VideoPlayerSettings")

	def settingsClosed(self, *_args):
		self["filelist"].setSortMode(config.plugins.mc_vp_sortmode.value)
		self.showFolder()

	def keyPosters(self):
		files = self["filelist"].files()
		if files:
			path = self.selectedVideo()
			self.session.openWithCallback(self.posterSelected, MC_Posters, files, files.index(path) if path in files else 0)

	def posterSelected(self, path=None, play=False):
		if path:
			self["filelist"].selectPath(path)
			self.showFolder()
			if play:
				self.start(path)

	# Information from TMDB

	def keyInformation(self):
		path = self.selectedVideo()
		if path:
			self.session.openWithCallback(self.showFolder, MC_VideoInfo, path)

	def askCovers(self):
		files = [path for path in self["filelist"].files() if not ownCover(path)]
		if not files:
			self.session.open(MessageBox, _("All videos of the folder have a cover."), MessageBox.TYPE_INFO, timeout=4)
			return
		count = len(files)
		self.session.openWithCallback(lambda answer: answer and self.loadCovers(files), MessageBox, ngettext("Search the cover of %d video on TMDB and save it next to the video?", "Search the covers of %d videos on TMDB and save them next to the videos?", count) % count, MessageBox.TYPE_YESNO)

	def loadCovers(self, files):
		self.coverJob = {"files": files, "index": 0, "found": 0}
		self.nextCover()

	def nextCover(self):
		job = self.coverJob
		if job["index"] >= len(job["files"]):
			self.showFolder()
			self.session.open(MessageBox, _("%d of %d covers found. The others can be searched one by one with the yellow key.") % (job["found"], len(job["files"])), MessageBox.TYPE_INFO)
			return
		self["currentfolder"].setText(_("Searching for covers: %d of %d") % (job["index"] + 1, len(job["files"])))
		background(self, self.coverFor, self.coverLoaded, job["files"][job["index"]])

	@staticmethod
	def coverFor(path):
		title, year, season, _episode = cleanTitle(splitext(basename(path))[0])
		hits = tmdbSearch(title, year, bool(season), currentLanguage())
		if hits is None:
			return None
		hit = tmdbSure(hits, title, year, bool(season))
		if hit:
			loadInformation(path, hit)
		return ownCover(path)

	def coverLoaded(self, found):
		job = self.coverJob
		if found is None:
			self.showFolder()
			self.session.open(MessageBox, _("TMDB does not answer."), MessageBox.TYPE_ERROR, timeout=5)
			return
		job["index"] += 1
		job["found"] += bool(found)
		self.nextCover()


class MC_VideoInfo(Screen, HelpableScreen):
	"""Information about a video from TMDB, can be saved next to the video if it is not on a media server."""

	def __init__(self, session, path):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.path = path
		self.setTitle(_("Information"))
		self["header"] = StaticText(_("Information"))
		self["title"] = Label()
		self["details"] = Label()
		self["text"] = ScrollLabel()
		self["cover"] = PictureBox()
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText("")
		self["key_yellow"] = StaticText(_("Other hits"))
		self["key_blue"] = StaticText(_("Other title"))
		self.hits, self.details, self.number = [], None, 0
		self.searchTitle, self.year, self.season, _episode = cleanTitle(nameOf(path))
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"cancel": (self.close, _("Close")),
			"red": (self.close, _("Close")),
			"ok": (self.keySave, _("Save cover and information")),
			"green": (self.keySave, _("Save cover and information")),
			"yellow": (self.keyHits, _("Select another hit")),
			"blue": (self.keyTitle, _("Search with another title")),
			"up": (self["text"].pageUp, _("One page up")),
			"down": (self["text"].pageDown, _("One page down")),
			"left": (self["text"].pageUp, _("One page up")),
			"right": (self["text"].pageDown, _("One page down"))
		}, prio=-1)
		self.onLayoutFinish.append(self.search)

	def search(self):
		self["title"].setText(self.searchTitle)
		self["details"].setText(_("Please wait..."))
		self["text"].setText("")
		self["key_green"].setText("")
		self["cover"].showFile(None)
		self.details = None
		background(self, tmdbSearch, self.searched, self.searchTitle, self.year, bool(self.season), currentLanguage())

	def searched(self, hits):
		self.hits = hits or []
		if not hits:
			self["details"].setText(_("TMDB does not answer.") if hits is None else _("Nothing found. The blue key searches with another title."))
			return
		sure = tmdbSure(hits, self.searchTitle, self.year, bool(self.season))
		if sure or len(hits) == 1:
			self.load(sure or hits[0])
		else:
			self["details"].setText(_("Several hits"))
			self.keyHits()

	def keyHits(self):
		if self.hits:
			choose(self, _("Please select"), [(f"{_('Series') if hit['media'] == 'tv' else _('Movie')}: {hit['title']}{f" ({hit['year']})" if hit['year'] else ''}", self.load, hit) for hit in self.hits])

	def keyTitle(self):
		self.session.openWithCallback(self.titleEntered, VirtualKeyBoard, title=_("Title of the movie or series"), text=self.searchTitle)

	def titleEntered(self, title):
		if title and title.strip():
			self.searchTitle, self.year = title.strip(), ""
			self.search()

	def load(self, hit):
		self["details"].setText(_("Please wait..."))
		self.number += 1
		number = self.number

		def job():
			details = tmdbDetails(hit, currentLanguage())
			return details, tmdbPoster(details, "w500", TMPDIR, f"poster{number % 5}")

		background(self, job, lambda result: number == self.number and self.showHit(result))

	def showHit(self, result):
		if not result:
			self["details"].setText(_("TMDB does not answer."))
			return
		self.details, poster = result
		details = self.details
		self["title"].setText(details["title"])
		parts = [details["date"], ", ".join(details["genres"]), _("%d min.") % details["runtime"] if details["runtime"] else "", f"TMDB {details['rating']}" if details["rating"] else ""]
		self["details"].setText("   ".join(filter(None, parts)))
		self["text"].setText(details["overview"] or _("There is no description."))
		self["cover"].showFile(poster)
		self["key_green"].setText(_("Save") if not isRemote(self.path) else "")

	def keySave(self):
		if not self.details or isRemote(self.path):
			return
		if ownCover(self.path) or any(isfile(splitext(self.path)[0] + extension) for extension in (".eit", ".txt")):
			self.session.openWithCallback(lambda answer: answer and self.save(), MessageBox, _("The video already has a cover or information. Overwrite it?"), MessageBox.TYPE_YESNO)
		else:
			self.save()

	def save(self):
		path, details = self.path, self.details
		self["details"].setText(_("Please wait..."))

		def job():
			base = splitext(path)[0]
			cover = not details["poster"] or bool(tmdbPoster(details, config.plugins.mc_vp.themoviedb_coversize.value, dirname(path), basename(base)))
			return saveInformation(path, details) and cover

		background(self, job, self.saved)

	def saved(self, result):
		if result:
			self.close()
		else:
			self["details"].setText("")
			self.session.open(MessageBox, _("Cover or information could not be saved."), MessageBox.TYPE_ERROR)


class MC_Posters(Screen, HelpableScreen):
	"""The videos of a folder with their covers, two rows with six videos each."""

	COLUMNS, ROWS = 6, 2

	def __init__(self, session, files, index):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("Video Player"))
		self["header"] = StaticText(_("Covers"))
		self.files = files
		self.index = index
		self.page = None
		self.count = self.COLUMNS * self.ROWS
		for number in range(self.count):
			self[f"cover{number}"] = Pixmap()
			self[f"name{number}"] = Label()
		self["frame"] = Label()
		self["currentfolder"] = Label()
		self["key_red"] = StaticText(_("Close"))
		self["key_yellow"] = StaticText(_("Information"))
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Play the video")),
			"cancel": (self.keyCancel, _("Back to the list")),
			"red": (self.keyCancel, _("Back to the list")),
			"yellow": (self.keyInformation, _("Search information and cover on the Internet")),
			"info": (self.keyInformation, _("Search information and cover on the Internet")),
			"left": (lambda: self.move(-1), _("Previous video")),
			"right": (lambda: self.move(1), _("Next video")),
			"up": (lambda: self.move(-self.COLUMNS), _("Move up")),
			"down": (lambda: self.move(self.COLUMNS), _("Move down")),
			"channelup": (lambda: self.move(-self.count), _("One page up")),
			"channeldown": (lambda: self.move(self.count), _("One page down"))
		}, prio=-1)
		self.onLayoutFinish.append(self.started)

	def started(self):
		size = self["cover0"].instance.size()
		self.loader = TileLoader(self, size.width(), size.height(), self.showCover)
		self.update()

	def showCover(self, number, pixmap):
		self[f"cover{number}"].instance.setPixmap(pixmap)

	def move(self, step):
		last = len(self.files) - 1
		if abs(step) == 1:
			self.index = (self.index + step) % len(self.files)
		else:
			self.index = min(max(self.index + step, 0), last)
		self.update()

	def update(self):
		page, place = divmod(self.index, self.count)
		if page != self.page:
			self.page = page
			files = self.files[page * self.count:(page + 1) * self.count]
			jobs = []
			for number in range(self.count):
				path = files[number] if number < len(files) else None
				self[f"name{number}"].setText(nameOf(path) if path else "")
				self[f"cover{number}"].setVisible(bool(path))
				if path:
					self.showCover(number, None)
					jobs.append((number, coverOf(path) or join(IMAGES, "no_cover.png")))
			self.loader.load(jobs)
		position = self[f"cover{place}"].instance.position()
		border = (self["frame"].instance.size().width() - self[f"cover{place}"].instance.size().width()) // 2
		self["frame"].move(position.x() - border, position.y() - border)
		self["currentfolder"].setText(f"{self.index + 1} / {len(self.files)}   {nameOf(self.files[self.index])}")

	def keyOk(self):
		self.close(self.files[self.index], True)

	def keyCancel(self):
		self.close(self.files[self.index], False)

	def keyInformation(self):
		self.session.openWithCallback(self.informationClosed, MC_VideoInfo, self.files[self.index])

	def informationClosed(self, *_args):
		self.page = None
		self.update()
