from os import listdir, remove
from os.path import basename, isdir, isfile, join, splitext
from random import choice
from sys import maxsize

from enigma import eActionMap, eServiceReference, eTimer

from Components.ActionMap import HelpableActionMap
from Components.config import config
from Components.Label import Label
from Components.Pixmap import MultiPixmap
from Components.ProgressBar import ProgressBar
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Tools.Directories import SCOPE_PLAYLIST, resolveFilename

from . import PLUGINPATH, _, ngettext
from .common import AUDIO, PICTURE, PLAYLIST, ListBase, MediaList, PictureBox, background, choose, deleteFile, findFiles, serviceReference
from .engine import Engine
from .net import findLyrics
from .playqueue import Entry
from .tags import localLyrics, parseLrc, parsePlaylist

STATES = ("stop", "play", "pause")
REPEAT_TEXTS = {"off": _("Repeat: off"), "single": _("Repeat: title"), "all": _("Repeat: all")}
SAVER_KEEPS = (113, 114, 115, 116)  # Mute, volume and power work while the screensaver is shown.


def timeText(seconds):
	minutes, seconds = divmod(int(seconds), 60)
	return f"{minutes // 60}:{minutes % 60:02}:{seconds:02}"


def toEntry(path):
	return Entry(path, splitext(basename(path))[0])


def loadPlaylist(path):
	"""Entries of a playlist file"""
	if not path.lower().endswith(".e2pls"):
		return [Entry(target, name) for target, name in parsePlaylist(path)]
	entries = []
	try:
		with open(path, encoding="utf-8", errors="surrogateescape") as f:
			for line in filter(None, (line.strip() for line in f)):
				reference = eServiceReference(line)
				target = reference.getPath()
				if target:
					entries.append(Entry(target if target.startswith("/") else line, reference.getName() or splitext(basename(target))[0]))
	except OSError as err:
		print(f"[BMediaCenter] Error: playlist '{path}' not read: {err}")
	return entries


def savePlaylist(path, entries):
	try:
		with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
			for entry in entries:
				reference = serviceReference(entry.path)
				reference.setName(entry.name)
				f.write(f"{reference.toString()}\n")
		return True
	except OSError as err:
		print(f"[BMediaCenter] Error: playlist '{path}' not saved: {err}")
		return False


class PlayerScreen(Screen, HelpableScreen):
	"""What the audio player, the playlist and the web radio have in common: state, cover, screensaver."""

	def __init__(self, session, header, engine=None, radio=False):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.header = header
		self.setTitle(header)
		self["header"] = StaticText(header)
		for color in ("red", "green", "yellow", "blue"):
			self[f"key_{color}"] = StaticText("")
		self["play"] = MultiPixmap()
		self["fileinfo"] = Label()
		self["coverArt"] = PictureBox()
		if not radio:
			self["elapsed"] = Label()
			self["remaining"] = Label()
			self["progress"] = ProgressBar()
			self.timeTimer = eTimer()
			self.timeTimer.callback.append(self.showTime)
			self.onShow.append(lambda: self.timeTimer.start(500))
			self.onHide.append(self.timeTimer.stop)
			self.onClose.append(self.timeTimer.stop)
		self["screensaver"] = PictureBox("#00000000")
		self.engine = engine or Engine(self, radio)
		self.saverShown = False
		self.swallow = False
		self.keysBound = False
		self.marked = None
		self.saverTimer = eTimer()
		self.saverTimer.callback.append(self.showSaver)
		self["playerActions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"playpause": (self.keyPlayPause, _("Play / pause")),
			"stop": (self.engine.stop, _("Stop")),
			"next": (self.engine.next, _("Next title")),
			"previous": (self.engine.previous, _("Previous title")),
			"channelup": (self.engine.next, _("Next title")),
			"channeldown": (self.engine.previous, _("Previous title")),
			"info": (self.keyLyrics, _("Show the lyrics"))
		}, prio=-1)
		if not radio:
			self["seekActions"] = HelpableActionMap(self, ["MC_MediaActions"], {
				"forward": (lambda: self.engine.jump(30), _("30 seconds forward")),
				"rewind": (lambda: self.engine.jump(-30), _("30 seconds back")),
				"1": (lambda: self.engine.jump(-15), _("15 seconds back")),
				"3": (lambda: self.engine.jump(15), _("15 seconds forward")),
				"4": (lambda: self.engine.jump(-60), _("1 minute back")),
				"6": (lambda: self.engine.jump(60), _("1 minute forward")),
				"7": (lambda: self.engine.jump(-300), _("5 minutes back")),
				"9": (lambda: self.engine.jump(300), _("5 minutes forward"))
			}, prio=-1)
		self.onLayoutFinish.append(self.started)
		self.onExecBegin.append(self.bindKeys)
		self.onExecEnd.append(self.releaseKeys)
		self.onClose.append(self.finished)

	def started(self):
		self.engine.onChange.append(self.update)
		self.update()

	def finished(self):
		self.saverTimer.stop()
		if self.update in self.engine.onChange:
			self.engine.onChange.remove(self.update)

	def update(self):
		self["play"].setPixmapNum(STATES.index(self.engine.state))
		self["fileinfo"].setText(self.engine.details() if self.engine.state != "stop" else "")
		self["coverArt"].showFile(self.engine.cover if self.engine.state != "stop" else None)
		title = self.engine.titleLine() if self.engine.state != "stop" else ""
		self.setTitle(title or self.header)  # The display of the receiver shows it.
		if self.saverShown and self.engine.state == "stop":
			self.restartSaver()

	def showTime(self):
		position, length = (self.engine.state != "stop" and self.engine.position()) or (0, 0)
		self["elapsed"].setText(timeText(position) if length else "")
		self["remaining"].setText(f"-{timeText(length - position)}" if length else "")
		self["progress"].setValue(int(position * 100 / length) if length else 0)

	def keyPlayPause(self):
		if self.engine.state == "stop":
			self.keyOk()
		else:
			self.engine.pause()

	def keyLyrics(self):
		if self.engine.state != "stop":
			self.session.open(MC_Lyrics, self.engine)

	def openSettings(self):
		from .MC_Settings import MC_Setup
		self.session.openWithCallback(self.settingsClosed, MC_Setup, "AudioPlayerSettings")

	def settingsClosed(self, *_args):
		if not self.engine.radio:
			self.engine.queue.repeat = config.plugins.mc_ap.repeat.value
			if self.engine.queue.shuffled != config.plugins.mc_ap.shuffle.value:
				self.engine.queue.setShuffle(config.plugins.mc_ap.shuffle.value)
			self.engine.changed()
		self.restartSaver()

	def keyRepeat(self):
		repeat = config.plugins.mc_ap.repeat
		repeat.selectNext()
		repeat.save()
		self.engine.setRepeat(repeat.value)

	def toggleShuffle(self):
		shuffle = config.plugins.mc_ap.shuffle
		shuffle.value = not shuffle.value
		shuffle.save()
		self.engine.queue.setShuffle(shuffle.value)

	def shuffleOption(self):
		return _("Turn shuffle off") if config.plugins.mc_ap.shuffle.value else _("Turn shuffle on"), self.toggleShuffle

	# Screensaver

	def bindKeys(self):
		if not self.keysBound:
			self.keysBound = True
			eActionMap.getInstance().bindAction("", -maxsize, self.keyPressed)
		self.restartSaver()

	def releaseKeys(self):
		if self.keysBound:  # enigma2 aborts if there is nothing to unbind.
			self.keysBound = False
			eActionMap.getInstance().unbindAction("", self.keyPressed)
		self.saverTimer.stop()

	def keyPressed(self, key, flag):
		if key in SAVER_KEEPS:
			return 0
		if flag == 0:  # The key that ends the screensaver does nothing else, also not when it is released.
			self.swallow = self.saverShown
			self.restartSaver()
		return int(self.swallow)

	def restartSaver(self):
		if self.saverShown:
			self.saverShown = False
			self["screensaver"].showFile(None)
		if config.plugins.mc_ap.showJpg.value:
			self.saverTimer.start(config.plugins.mc_ap.jpg_delay.value * 1000, True)
		else:
			self.saverTimer.stop()

	def showSaver(self):
		if self.engine.state == "play":
			picture = self.saverPicture()
			if picture:
				self.saverShown = True
				self["screensaver"].showFile(picture)
		self.saverTimer.start(config.plugins.mc_ap.jpg_delay.value * 1000, True)

	def saverPicture(self):
		kind = config.plugins.mc_ap.whichjpg.value
		if kind == "cover":
			return self.engine.cover or self.pictureFrom(join(PLUGINPATH, "saver"))
		return (self.pictureFrom(kind) if isdir(kind) else None) or self.pictureFrom(join(PLUGINPATH, "saver"))

	def pictureFrom(self, directory):
		try:
			pictures = [name for name in listdir(directory) if splitext(name)[1].lower() in PICTURE]
		except OSError:
			return None
		others = [name for name in pictures if join(directory, name) != self["screensaver"].wanted]
		return join(directory, choice(others or pictures)) if pictures else None


class MC_AudioPlayer(PlayerScreen):
	def __init__(self, session):
		PlayerScreen.__init__(self, session, _("Audio Player"))
		self["filelist"] = MediaList(config.plugins.mc_ap.lastDir.value, AUDIO | PLAYLIST, config.plugins.mc_ap_sortmode.value)
		self["currentfolder"] = Label()
		self["key_yellow"].setText(_("Add to playlist"))
		self["key_blue"].setText(_("Settings"))
		self["key_info"] = StaticText(_("Lyrics"))
		self["key_menu"] = StaticText(_("Menu"))
		filelist = self["filelist"]
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Play the title or open the folder")),
			"cancel": (self.keyCancel, _("Close the audio player")),
			"up": (filelist.moveUp, _("Move up")),
			"down": (filelist.moveDown, _("Move down")),
			"left": (filelist.pageUp, _("One page up")),
			"right": (filelist.pageDown, _("One page down")),
			"menu": (self.keyMenu, _("Open the menu")),
			"red": (self.keyPlaylist, _("Show the playlist")),
			"green": (self.keyRepeat, _("Change the repeat")),
			"yellow": (self.keyAdd, _("Add the title or the folder to the playlist")),
			"blue": (self.openSettings, _("Open the settings"))
		}, prio=-1)
		self.onClose.append(self.saveDirectory)

	def update(self):
		PlayerScreen.update(self)
		count = len(self.engine.playlist)
		self["key_red"].setText(f"{_('Playlist')} ({count})" if count else _("Playlist"))
		self["key_green"].setText(REPEAT_TEXTS[self.engine.queue.repeat])
		self.showFolder()
		entry = self.engine.queue.current
		if entry != self.marked:  # The selection follows the music within a folder.
			previous, self.marked = self.marked, entry
			if entry and previous and self["filelist"].getPath() == previous.path:
				self["filelist"].selectPath(entry.path)

	def showFolder(self):
		filelist = self["filelist"]
		self["currentfolder"].setText(_("Search result") if filelist.found is not None else filelist.directory or _("List of storage devices"))

	def keyOk(self):
		filelist = self["filelist"]
		path = filelist.getPath()
		if filelist.isDirectory():
			filelist.descend()
			self.showFolder()
		elif path and splitext(path)[1].lower() in PLAYLIST:
			self.engine.clearPlaylist()
			self.engine.addToPlaylist(loadPlaylist(path))
			if self.engine.playlist:
				self.engine.playPlaylist(0)
				self.keyPlaylist()
			else:
				self.session.open(MessageBox, _("The playlist is empty or cannot be read."), MessageBox.TYPE_INFO, timeout=5)
		elif path:
			entry = self.engine.queue.current
			if entry and entry.path == path and self.engine.state != "stop" and not self.engine.playsPlaylist:
				self.engine.pause()
				return
			files = [name for name in filelist.files() if splitext(name)[1].lower() in AUDIO]
			self.engine.playEntries([toEntry(name) for name in files], files.index(path))

	def keyCancel(self):
		if self["filelist"].found is not None:
			self["filelist"].changeDirectory(self["filelist"].directory)
			self.showFolder()
		else:
			self.close()

	def keyPlaylist(self):
		self.session.open(MC_AudioPlaylist, self.engine)

	def keyAdd(self):
		filelist = self["filelist"]
		path = filelist.getPath()
		if not path or filelist.isParent():
			return
		if filelist.isDirectory():
			background(self, findFiles, self.folderFound, path, AUDIO)
		elif splitext(path)[1].lower() in PLAYLIST:
			self.engine.addToPlaylist(loadPlaylist(path))
		else:
			self.engine.addToPlaylist([toEntry(path)])
			filelist.moveDown()

	def folderFound(self, files):
		self.engine.addToPlaylist([toEntry(path) for path in files or []])
		count = len(files or [])
		self.session.open(MessageBox, ngettext("%d title added to the playlist.", "%d titles added to the playlist.", count) % (count,), MessageBox.TYPE_INFO, timeout=4)

	def keyMenu(self):
		filelist = self["filelist"]
		options = []
		if filelist.directory:
			options.append((_("Search in this folder"), self.keySearch))
		if filelist.getPath() and not filelist.isParent():
			options.append((_("Add folder to the playlist") if filelist.isDirectory() else _("Add to playlist"), self.keyAdd))
		options.append(self.shuffleOption())
		if filelist.getPath() and not filelist.isDirectory():
			options.append((_("Delete file"), self.askDelete, filelist.getPath()))
		options.append((_("Settings"), self.openSettings))
		choose(self, _("Menu"), options)

	def keySearch(self):
		self.session.openWithCallback(self.search, VirtualKeyBoard, title=_("Search for title or folder"), text="")

	def search(self, text):
		if text and text.strip():
			background(self, findFiles, self.searched, self["filelist"].directory, AUDIO, text)

	def searched(self, files):
		if files:
			self["filelist"].showFound(files)
			self.showFolder()
		else:
			self.session.open(MessageBox, _("Nothing found."), MessageBox.TYPE_INFO, timeout=4)

	def askDelete(self, path):
		self.session.openWithCallback(lambda answer: answer and self.delete(path), MessageBox, f"{_('Do you really want to delete this file?')}\n{path}", MessageBox.TYPE_YESNO, default=False)

	def delete(self, path):
		entry = self.engine.queue.current
		if entry and entry.path == path:
			self.engine.stop()
		error = deleteFile(path)
		if error:
			self.session.open(MessageBox, f"{_('The file was not deleted.')}\n{error}", MessageBox.TYPE_ERROR)
			return
		if not self.engine.playsPlaylist:
			self.engine.queue.remove(next((index for index, entry in enumerate(self.engine.queue.entries) if entry.path == path), -1))
		self["filelist"].refresh()

	def settingsClosed(self, *_args):
		PlayerScreen.settingsClosed(self)
		self["filelist"].setSortMode(config.plugins.mc_ap_sortmode.value)

	def saveDirectory(self):
		config.plugins.mc_ap.lastDir.value = self["filelist"].directory or "/"
		config.plugins.mc_ap.lastDir.save()


class PlayListBox(ListBase):
	def __init__(self):
		ListBase.__init__(self)
		self.playing = -1

	def iconName(self, _data):
		return "music"

	def showTitles(self, entries, playing, index=None):
		self.playing = playing
		self.setEntries([(number, f"{'▶ ' if number == playing else ''}{number + 1}.  {entry.name}") for number, entry in enumerate(entries)], self.getSelectedIndex() if index is None else index)


class MC_AudioPlaylist(PlayerScreen):
	def __init__(self, session, engine):
		PlayerScreen.__init__(self, session, _("Playlist"), engine)
		self["playlist"] = PlayListBox()
		self["key_red"].setText(_("Remove"))
		self["key_yellow"].setText(_("Load"))
		self["key_blue"].setText(_("Save"))
		self["key_info"] = StaticText(_("Lyrics"))
		self["key_menu"] = StaticText(_("Menu"))
		self["currentfolder"] = Label()
		self.shownList = None
		playlist = self["playlist"]
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Play the title")),
			"cancel": (self.close, _("Close the playlist, the music goes on")),
			"up": (playlist.moveUp, _("Move up")),
			"down": (playlist.moveDown, _("Move down")),
			"left": (playlist.pageUp, _("One page up")),
			"right": (playlist.pageDown, _("One page down")),
			"menu": (self.keyMenu, _("Open the menu")),
			"red": (self.keyRemove, _("Remove the title from the playlist")),
			"green": (self.keyRepeat, _("Change the repeat")),
			"yellow": (self.keyLoad, _("Load a playlist")),
			"blue": (self.keySave, _("Save the playlist"))
		}, prio=-1)

	def update(self):
		PlayerScreen.update(self)
		engine = self.engine
		self["key_green"].setText(REPEAT_TEXTS[engine.queue.repeat])
		playing = engine.queue.index if engine.playsPlaylist and engine.state != "stop" else -1
		state = (engine.playlist[:], playing)
		if state != self.shownList:
			self["playlist"].showTitles(engine.playlist, playing, playing if self.shownList is None else None)
			self.shownList = state
		count = len(engine.playlist)
		self["currentfolder"].setText(ngettext("%d title", "%d titles", count) % count)

	def keyOk(self):
		index = self["playlist"].getSelectedIndex()
		engine = self.engine
		if engine.playsPlaylist and index == engine.queue.index and engine.state != "stop":
			engine.pause()
		elif 0 <= index < len(engine.playlist):
			engine.playPlaylist(index)

	def keyRemove(self):
		self.engine.removeFromPlaylist(self["playlist"].getSelectedIndex())

	def saved(self):
		directory = resolveFilename(SCOPE_PLAYLIST)
		try:
			return [(name[:-6], join(directory, name)) for name in sorted(listdir(directory), key=str.casefold) if name.endswith(".e2pls")]
		except OSError:
			return []

	def keyMenu(self):
		options = [self.shuffleOption()]
		if self.engine.playlist:
			options.append((_("Clear the playlist"), self.engine.clearPlaylist))
		if self.saved():
			options.append((_("Delete a saved playlist"), self.keyDelete))
		options.append((_("Settings"), self.openSettings))
		choose(self, _("Menu"), options)

	def keyLoad(self):
		saved = self.saved()
		if saved:
			choose(self, _("Load a playlist"), [(name, self.load, path) for name, path in saved])
		else:
			self.session.open(MessageBox, _("There is no saved playlist."), MessageBox.TYPE_INFO, timeout=4)

	def load(self, path):
		self.engine.clearPlaylist()
		self.engine.addToPlaylist(loadPlaylist(path))

	def keySave(self):
		if self.engine.playlist:
			self.session.openWithCallback(self.save, VirtualKeyBoard, title=_("Name of the playlist"), text="")

	def save(self, name):
		name = (name or "").replace("/", "-").strip(" .")
		if not name:
			return
		path = join(resolveFilename(SCOPE_PLAYLIST), f"{name}.e2pls")
		if isfile(path):
			self.session.openWithCallback(lambda answer: answer and self.write(path), MessageBox, _("The playlist already exists. Overwrite it?"), MessageBox.TYPE_YESNO)
		else:
			self.write(path)

	def write(self, path):
		if not savePlaylist(path, self.engine.playlist):
			self.session.open(MessageBox, _("The playlist was not saved."), MessageBox.TYPE_ERROR)

	def keyDelete(self):
		choose(self, _("Delete a saved playlist"), [(name, self.askDelete, name, path) for name, path in self.saved()])

	def askDelete(self, name, path):
		self.session.openWithCallback(lambda answer: answer and self.delete(path), MessageBox, f"{_('Do you really want to delete this file?')}\n{name}", MessageBox.TYPE_YESNO, default=False)

	def delete(self, path):
		try:
			remove(path)
		except OSError as err:
			self.session.open(MessageBox, f"{_('The file was not deleted.')}\n{err.strerror}", MessageBox.TYPE_ERROR)


class MC_Lyrics(Screen, HelpableScreen):
	LINES = 9

	def __init__(self, session, engine):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.engine = engine
		self["header"] = StaticText(_("Lyrics"))
		self["headertext"] = Label()
		self["resulttext"] = Label()
		self["lyric_text"] = ScrollLabel()
		self["coverArt"] = PictureBox()
		for number in range(self.LINES):
			self[f"line{number}"] = Label()
		self.lyrics = []
		self.position = None
		self.offset = 0.0
		self.key = None
		self.timer = eTimer()
		self.timer.callback.append(self.follow)
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"cancel": (self.close, _("Close")),
			"info": (self.close, _("Close")),
			"up": (self["lyric_text"].pageUp, _("One page up")),
			"down": (self["lyric_text"].pageDown, _("One page down")),
			"left": (lambda: self.shift(-0.5), _("Show the lines later")),
			"right": (lambda: self.shift(0.5), _("Show the lines earlier")),
			"playpause": (self.engine.pause, _("Play / pause")),
			"next": (self.engine.next, _("Next title")),
			"previous": (self.engine.previous, _("Previous title")),
			"stop": (self.engine.stop, _("Stop"))
		}, prio=-1)
		self.onLayoutFinish.append(self.started)
		self.onClose.append(self.finished)

	def started(self):
		self.engine.onChange.append(self.update)
		self.update()

	def finished(self):
		self.timer.stop()
		if self.update in self.engine.onChange:
			self.engine.onChange.remove(self.update)

	def update(self):
		if self.engine.state == "stop":
			self.close()
			return
		self["coverArt"].showFile(self.engine.cover)
		self["headertext"].setText(self.engine.titleLine())
		self.setTitle(self.engine.titleLine() or _("Lyrics"))
		entry, info = self.engine.queue.current, self.engine.info
		key = (entry, info.get("artist"), info.get("title"))
		if key != self.key:
			self.key = key
			self.offset = 0.0
			self.showLyrics("", "")
			self["resulttext"].setText(_("Searching for lyrics..."))
			position = self.engine.position()
			background(self, self.search, lambda result: self.found(key, result), entry.path, info.get("artist", ""), info.get("title", ""), info.get("album", ""), position[1] if position and not self.engine.radio else 0)

	@staticmethod
	def search(path, artist, title, album, duration):
		text, timed = localLyrics(path) if path.startswith("/") else ("", "")
		if text:
			return text, timed, _("Lyrics from the file")
		if not config.plugins.mc_ap.onlinelyrics.value:
			return "", "", _("No lyrics found")
		if not artist or not title:
			return "", "", _("No lyrics found: artist or title is unknown")
		result = findLyrics(artist, title, album, duration)
		if result is None:
			return "", "", _("lrclib.net does not answer")
		return (*result, _("Lyrics from lrclib.net") if any(result) else _("No lyrics found"))

	def found(self, key, result):
		if key == self.key:
			text, timed, message = result or ("", "", _("No lyrics found"))
			if self.engine.radio:  # Nobody knows when the station started the title.
				text, timed = text or "\n".join(line for _time, line in parseLrc(timed)), ""
			self["resulttext"].setText(message)
			self.showLyrics(text, timed)

	def showLyrics(self, text, timed):
		self.lyrics = parseLrc(timed)
		self.position = None
		self["lyric_text"].setText("" if self.lyrics else text)
		for number in range(self.LINES):
			self[f"line{number}"].setText("")
		if self.lyrics:
			self.follow()
		else:
			self.timer.stop()

	def shift(self, seconds):
		if self.lyrics:
			self.offset += seconds
			self["resulttext"].setText(_("Shifted by %.1f seconds") % self.offset)
			self.follow()
		elif seconds < 0:
			self["lyric_text"].pageUp()
		else:
			self["lyric_text"].pageDown()

	def follow(self):
		self.timer.start(300, True)
		position = self.engine.position()
		if not position:
			return
		current = -1
		for index, (time, _line) in enumerate(self.lyrics):
			if time > position[0] + self.offset:
				break
			current = index
		if current != self.position:
			self.position = current
			for number in range(self.LINES):
				index = current - self.LINES // 2 + number
				self[f"line{number}"].setText(self.lyrics[index][1] if 0 <= index < len(self.lyrics) else "")
