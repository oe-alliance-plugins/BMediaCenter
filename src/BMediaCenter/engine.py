# Plays music and web radio. Belongs to one screen, the playlist and the lyrics on top of it use the same engine.
from os.path import dirname, isfile, join
from time import monotonic

from enigma import eTimer, iPlayableService, iServiceInformation

from Components.config import config
from Components.ServiceEventTracker import ServiceEventTracker
from Screens.MessageBox import MessageBox

from . import _
from .common import TMPDIR, Downmix, background, serviceReference
from .net import findCover, loadPicture, radioClick
from .playqueue import PlayQueue
from .servers import network

COVER_EVENT = getattr(iPlayableService, "evUpdateIDv3Cover", iPlayableService.evUser + 13)
TAG_EVENTS = {getattr(iPlayableService, name) for name in ("evUpdatedInfo", "evUpdateTags", "evUpdatedEventInfo") if hasattr(iPlayableService, name)}
EMBEDDED_COVER = "/tmp/.id3coverart"
MAX_COVERS = 20  # Loaded covers in the memory of the receiver
FOLDER_COVERS = ("cover.jpg", "Cover.jpg", "folder.jpg", "Folder.jpg", "front.jpg", "Front.jpg", "cover.png", "Cover.png", "folder.png", "Folder.png")
TAGS = (("title", "sTagTitle"), ("artist", "sTagArtist"), ("album", "sTagAlbum"), ("year", "sTagDate"), ("genre", "sTagGenre"), ("comment", "sTagComment"))


class Engine:
	def __init__(self, screen, radio=False):
		self.screen = screen
		self.session = screen.session
		self.radio = radio
		self.queue = PlayQueue()
		self.queue.repeat = "off" if radio else config.plugins.mc_ap.repeat.value
		self.queue.setShuffle(not radio and config.plugins.mc_ap.shuffle.value)
		self.playlist = []  # The playlist of the user
		self.playsPlaylist = False  # The queue is the playlist, not a folder.
		self.state = "stop"
		self.info = {}
		self.cover = None
		self.ownCover = False
		self.searched = {}
		self.jobs = 0
		self.failures = 0
		self.setClock(0)
		self.onChange = []
		self.downmix = Downmix()
		self.infoTimer = eTimer()
		self.infoTimer.callback.append(self.readInfo)
		events = dict.fromkeys(TAG_EVENTS, self.readInfo)
		events.update({
			COVER_EVENT: self.embeddedCover,
			iPlayableService.evGstreamerPlayStarted: self.playStarted,
			iPlayableService.evEOF: self.ended,
			iPlayableService.evUser + 11: self.decodeError,
			iPlayableService.evUser + 12: self.pluginError
		})
		self.eventTracker = ServiceEventTracker(screen=screen, eventmap=events)
		screen.onClose.append(self.close)

	def close(self):
		self.infoTimer.stop()
		self.onChange = []
		self.session.nav.stopService()
		self.downmix.restore()

	def changed(self):
		for callback in self.onChange[:]:
			callback()

	# Playback

	def playEntries(self, entries, index=0):
		self.queue.set(entries, index)
		self.playsPlaylist = False
		self.play()

	def playPlaylist(self, index):
		if self.playsPlaylist:
			self.queue.select(index)
		else:
			self.queue.set(self.playlist, index)
			self.playsPlaylist = True
		self.play()

	def addToPlaylist(self, entries):
		self.playlist += entries
		if self.playsPlaylist:
			self.queue.add(entries)
		self.changed()

	def removeFromPlaylist(self, index):
		if 0 <= index < len(self.playlist):
			del self.playlist[index]
			if self.playsPlaylist:
				if index == self.queue.index:
					self.stop()
				self.queue.remove(index)
			self.changed()

	def clearPlaylist(self):
		self.playlist = []
		self.playsPlaylist = False  # What is playing goes on.
		self.changed()

	def play(self):
		entry = self.queue.current
		if not entry:
			return
		self.session.nav.stopService()  # Otherwise the same title is not started again.
		self.info = {"title": entry.name, **network.tags(entry.path)}
		self.ownCover = False
		self.searched = {key: cover for key, cover in self.searched.items() if cover}  # Search again for the others.
		self.cover = self.folderCover(entry.path) if not self.radio else None
		self.state = "play"
		self.setClock(0)
		reference = serviceReference(entry.path)
		if self.radio:
			reference.setName(entry.name)
			if entry.logo:
				self.loadCover(entry, entry.logo, "logo")
			if entry.uuid:
				background(self.screen, radioClick, lambda _result: None, entry.uuid)
		self.session.nav.playService(reference)
		self.infoTimer.start(2000, True)
		self.changed()

	def stop(self):
		self.infoTimer.stop()
		self.state = "stop"
		self.failures = 0
		self.session.nav.stopService()
		self.changed()

	def pause(self):
		service = self.session.nav.getCurrentService()
		pausable = service and service.pause()
		if not pausable:
			return
		if self.state == "play":
			position = self.position()
			self.setClock(position[0] if position else 0)
			pausable.pause()
			self.state = "pause"
		elif self.state == "pause":
			pausable.unpause()
			self.setClock(self.clockPosition)
			self.state = "play"
		self.changed()

	def next(self):
		if self.queue.step(1):
			self.play()

	def previous(self):
		position = self.position()
		if position and position[0] > 5 and not self.radio:  # As in other players: first back to the beginning
			self.seek(0)
		elif self.queue.step(-1):
			self.play()

	def ended(self):
		if self.state == "stop":
			return
		if self.radio:  # The connection was closed.
			self.stop()
		elif self.queue.finished():
			self.play()
		else:
			self.stop()

	def setRepeat(self, repeat):
		self.queue.repeat = repeat
		self.changed()

	def seekable(self):
		service = self.session.nav.getCurrentService()
		return service and service.seek()

	def playStarted(self):
		if self.state == "play" and not self.started:
			self.setClock(0)
			self.started = True

	def setClock(self, position):
		self.started = position > 0
		self.clockPosition = position
		self.clockTime = monotonic()

	def position(self):
		"""(position, length) in seconds, None if unknown. Without a video the clock of the decoder cannot be used:
		some receivers do not set it back for a new title, others report 0 for a long time."""
		seekable = self.seekable()
		if not seekable or self.radio or self.state == "stop":
			return None
		length = seekable.getLength()
		total = length[1] / 90000 if length and not length[0] else 0
		seconds = self.clockPosition
		if self.state == "play":
			seconds += monotonic() - self.clockTime
		return min(seconds, total) if total else seconds, total

	def jump(self, seconds):
		position = self.position()
		if position and position[1]:
			self.seek(max(0, min(position[0] + seconds, position[1] - 1)))

	def seek(self, seconds):
		seekable = self.seekable()
		if seekable:
			seekable.seekTo(int(seconds * 90000))
			self.setClock(seconds)
			self.started = True

	# Information

	def readInfo(self):
		entry = self.queue.current
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		if not entry or not info or self.state == "stop":
			return
		self.failures = 0
		values = {}
		for name, tag in TAGS:
			value = info.getInfoString(getattr(iServiceInformation, tag))
			if value:
				values[name] = " ".join(value.split())
		if self.radio:
			values["station"] = entry.name
			artist, separator, title = values.get("title", "").partition(" - ")
			if separator and not values.get("artist"):
				values["artist"], values["title"] = artist.strip(), title.strip()
			self.infoTimer.start(10000, True)
		else:
			values = {"title": entry.name, **network.tags(entry.path), **values}
		if values != self.info:
			self.info = values
			self.changed()
		self.searchCover()

	def details(self):
		names = {"station": _("Station"), "title": _("Title"), "artist": _("Artist"), "album": _("Album"), "year": _("Year"), "genre": _("Genre"), "comment": _("Comment")}
		return "\n".join(f"{text}: {self.info[name]}" for name, text in names.items() if self.info.get(name))

	def titleLine(self):
		"""For the display of the receiver"""
		return " - ".join(self.info[name] for name in ("artist", "title") if self.info.get(name)) or self.info.get("station", "")

	# Cover: from the file, from the folder or the media server, from the Internet

	def folderCover(self, path):
		if path.startswith("/"):
			return next((join(dirname(path), name) for name in FOLDER_COVERS if isfile(join(dirname(path), name))), None)
		return network.cover(path) or None

	def embeddedCover(self):
		if self.state != "stop" and isfile(EMBEDDED_COVER):
			self.ownCover = True
			self.cover = EMBEDDED_COVER
			self.changed()

	def searchCover(self):
		key = (self.info.get("artist"), self.info.get("title"))
		if not config.plugins.mc_ap.onlinecover.value or not all(key) or self.ownCover or (self.cover and not self.radio):
			return
		if key in self.searched:
			self.useCover(self.searched[key])
			return
		self.searched[key] = None
		entry = self.queue.current
		self.jobs += 1
		name = f"cover{self.jobs % MAX_COVERS}"

		def job():
			url = findCover(*key)
			return loadPicture(url, TMPDIR, name) if url else None

		def finished(path):
			if path:
				self.searched = {known: cover for known, cover in self.searched.items() if cover != path}
				self.searched[key] = path
				if entry == self.queue.current and key == (self.info.get("artist"), self.info.get("title")) and not self.ownCover:
					self.useCover(path)

		background(self.screen, job, finished)

	def useCover(self, path):
		if path and path != self.cover and isfile(path):
			self.cover = path
			self.changed()

	def loadCover(self, entry, url, name):
		def finished(path):
			if path and entry == self.queue.current and not self.cover:
				self.cover = path
				self.changed()

		background(self.screen, loadPicture, finished, url, TMPDIR, name)

	# Errors

	def decodeError(self):
		service = self.session.nav.getCurrentService()
		codec = service.info().getInfoString(iServiceInformation.sVideoType) if service else ""
		self.failed(_("The receiver cannot decode %s.") % codec)

	def pluginError(self):
		service = self.session.nav.getCurrentService()
		self.failed(service.info().getInfoString(iServiceInformation.sUser + 12) if service else "")

	def failed(self, message):
		entry = self.queue.current
		name = entry.name if entry else ""
		self.failures += 1
		if self.radio or self.failures >= min(3, len(self.queue.entries)) or not self.queue.finished():
			self.stop()
		else:
			self.play()  # One bad file does not end the playback of a folder.
		self.session.open(MessageBox, f"{name}\n{message}".strip(), MessageBox.TYPE_ERROR, timeout=10)
