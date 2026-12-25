# Shared by all screens: paths, skin, lists, pictures, background jobs.
from os import listdir, makedirs, remove, scandir, sep, walk
from os.path import basename, dirname, getmtime, isdir, isfile, join, normpath, splitext

from enigma import BT_KEEP_ASPECT_RATIO, BT_SCALE, RT_HALIGN_LEFT, RT_VALIGN_CENTER, eListboxPythonMultiContent, ePicLoad, eServiceReference, gFont, getDesktop
from skin import domScreens, loadSkin
from twisted.internet.threads import deferToThread

from Components.config import config
from Components.Harddisk import harddiskmanager
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryPixmapAlphaBlend, MultiContentEntryText
from Components.Pixmap import Pixmap
from Screens.ChoiceBox import ChoiceBox
from Tools.Directories import SCOPE_CURRENT_SKIN, resolveFilename
from Tools.LoadPixmap import LoadPixmap

from . import PLUGINPATH, _
from . import settings  # noqa: F401 pylint: disable=unused-import # defines the settings before a screen uses them

SKINPATH = join(PLUGINPATH, "skins/defaultHD/")
IMAGES = join(SKINPATH, "images/")
TMPDIR = "/tmp/bmediacenter/"
DJMOUNT = "/usr/bin/djmount"

AUDIO = frozenset((".mp3", ".mp2", ".m4a", ".m2a", ".mka", ".flac", ".ogg", ".oga", ".opus", ".wav", ".wave", ".wma", ".wv", ".ra", ".ac3", ".aac", ".ape", ".dts"))
PLAYLIST = frozenset((".m3u", ".m3u8", ".pls", ".e2pls"))
PICTURE = frozenset((".jpg", ".jpeg", ".jpe", ".png", ".bmp", ".gif", ".webp"))
DISC = frozenset((".iso", ".img"))
VIDEO = frozenset((".ts", ".trp", ".m2ts", ".mts", ".mkv", ".mp4", ".m4v", ".mov", ".avi", ".divx", ".mpg", ".mpeg", ".mpe", ".vob", ".dat", ".wmv", ".asf", ".flv", ".ogm", ".ogv", ".webm", ".3gp", ".rm", ".rmvb")) | DISC
HIDDEN = frozenset(("bin", "boot", "dev", "dev.static", "etc", "lib", "lib64", "proc", "ram", "root", "run", "sbin", "sys", "tmp", "usr", "var"))  # In the root directory
ICON_NAMES = ((AUDIO, "music"), (PLAYLIST, "playlist"), (PICTURE, "picture"), (VIDEO, "movie"))
MAX_FOUND = 1000


def scale(value):  # The sizes in the code are meant for FHD as in the skin.
	return value * getDesktop(0).size().width() // 1920


def loadPluginSkin():
	# Also needed again after enigma2 has reloaded its skins: that drops the screens of the plugins.
	screen = domScreens.get("DMC_MainMenu")
	if not screen or not str(screen[1]).startswith(SKINPATH.rstrip(sep)):
		loadSkin(join(SKINPATH, "skin.xml"))


def createTempDir():
	try:
		makedirs(TMPDIR, exist_ok=True)
	except OSError as err:
		print(f"[BMediaCenter] Error: '{TMPDIR}' not created: {err}")


def clearTempDir():
	try:
		for name in listdir(TMPDIR):
			remove(join(TMPDIR, name))
	except OSError:
		pass


def background(screen, function, callback, *args, **kwargs):
	"""Runs the function in a thread and hands its result to the callback, unless the screen was closed. None after an error."""
	def finished(result):
		if not getattr(screen, "isClosed", False):
			callback(result)

	def failed(failure):
		print(f"[BMediaCenter] Error: background job {function.__name__} failed: {failure.getTraceback()}")
		finished(None)

	job = deferToThread(function, *args, **kwargs)
	job.addCallbacks(finished, failed)
	job.addErrback(lambda failure: print(f"[BMediaCenter] Error: {failure.getTraceback()}"))


def choose(screen, title, options):
	"""Shows a menu of (text, function, arguments...) and calls the selected function."""
	screen.session.openWithCallback(lambda answer: answer and answer[1](*answer[2:]), ChoiceBox, title=title, list=options)


def serviceReference(path):
	"""For a file, an address or a line of an e2pls playlist."""
	if path[:1].isdigit() and path.count(":") >= 10 and "://" not in path.split(":", 1)[0]:
		return eServiceReference(path)
	extension = splitext(path)[1].lower() if path.startswith("/") else ""
	return eServiceReference({".ts": 1, ".trp": 1, ".m2ts": 3, ".mts": 3}.get(extension, 4097), 0, path)


def sortKey(mode):
	kind = mode.split(".")[0]
	if kind == "1":
		return lambda entry: entry[3]
	if kind == "2":
		return lambda entry: entry[4]
	return lambda entry: naturalKey(entry[2])


def naturalKey(name):  # "Track 2" before "Track 10"
	parts, digits = [], False
	for char in name.casefold():
		if parts and char.isdigit() == digits:
			parts[-1] += char
		else:
			parts.append(char)
			digits = char.isdigit()
	return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in parts]


def visible(directory, name):
	return not name.startswith(".") and not (normpath(directory) == sep and name in HIDDEN)


def fileEntry(directory, item, withState):
	"""(path, isDirectory, name, time, size), the last two only if the files are sorted by them."""
	if item.is_dir():
		return join(directory, item.name, ""), True, item.name, 0, 0
	state = item.stat() if withState else None
	return join(directory, item.name), False, item.name, state.st_mtime if state else 0, state.st_size if state else 0


def scanDirectory(directory, extensions, sortMode="0.0"):
	"""(directories, files) as made by fileEntry()"""
	directories, files = [], []
	try:
		with scandir(directory) as found:
			for item in found:
				if not item.name.startswith("."):
					try:
						entry = fileEntry(directory, item, sortMode[0] != "0")
					except OSError:  # Broken link
						continue
					if entry[1] and visible(directory, item.name):
						directories.append(entry)
					elif not entry[1] and splitext(item.name)[1].lower() in extensions:
						files.append(entry)
	except OSError as err:
		print(f"[BMediaCenter] Error: directory '{directory}' not read: {err}")
	directories.sort(key=sortKey("0.0"))
	files.sort(key=sortKey(sortMode), reverse=sortMode.endswith(".1"))
	return directories, files


def findFiles(directory, extensions, text=""):
	"""All files below the directory whose name contains all the words."""
	words, found = text.casefold().split(), []
	for root, directories, files in walk(directory):
		directories[:] = sorted((name for name in directories if visible(root, name)), key=naturalKey)
		folder = basename(normpath(root)).casefold()
		for name in sorted(files, key=naturalKey):
			if splitext(name)[1].lower() in extensions and not name.startswith(".") and all(word in f"{folder} {name.casefold()}" for word in words):
				found.append(join(root, name))
		if len(found) >= MAX_FOUND:
			return found[:MAX_FOUND]
	return found


class ListBase(MenuList):
	"""List with an icon and a text per line. Font and height come from the skin."""

	def __init__(self):
		MenuList.__init__(self, [], content=eListboxPythonMultiContent)
		self.font, self.lineHeight, self.lineWidth = ("Regular", scale(32)), scale(45), scale(700)
		self.icons = {}
		self.startIndex = 0  # The selection cannot be set before the widget exists.
		self.setFonts()

	def setFonts(self):
		self.l.setFont(0, gFont(*self.font))
		self.l.setItemHeight(self.lineHeight)

	def applySkin(self, desktop, screen):
		attributes = []
		for name, value in self.skinAttributes or []:
			if name == "font":
				family, _separator, size = value.partition(";")
				self.font = (family.strip(), scale(int(size)))
			elif name == "itemHeight":
				self.lineHeight = scale(int(value))
			else:
				attributes.append((name, value))
		self.skinAttributes = attributes
		result = MenuList.applySkin(self, desktop, screen)
		self.lineWidth = self.instance.size().width()
		self.setFonts()
		self.setList([self.buildLine(*line[0]) for line in self.list])
		self.moveToIndex(self.startIndex)
		return result

	def moveUp(self):
		parent = super()
		(parent.goLineUp if hasattr(parent, "goLineUp") else parent.moveUp)()  # openATV or OpenViX

	def moveDown(self):
		parent = super()
		(parent.goLineDown if hasattr(parent, "goLineDown") else parent.moveDown)()

	def icon(self, name):
		if name not in self.icons:
			self.icons[name] = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, f"extensions/{name}.png")) if name else None
		return self.icons[name]

	def buildLine(self, data, text):
		size = self.lineHeight - scale(8)
		line = [(data, text)]
		left = scale(10)
		picture = self.icon(self.iconName(data))
		if picture:
			line.append(MultiContentEntryPixmapAlphaBlend(pos=(left, scale(4)), size=(size, size), png=picture, flags=BT_SCALE | BT_KEEP_ASPECT_RATIO))
			left += size + scale(12)
		line.append(MultiContentEntryText(pos=(left, 0), size=(self.lineWidth - left - scale(20), self.lineHeight), font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=text))
		return line

	def iconName(self, _data):
		return ""

	def setEntries(self, entries, index=0):  # (data, text)
		self.setList([self.buildLine(data, text) for data, text in entries])
		self.startIndex = min(max(index, 0), max(len(entries) - 1, 0))
		self.moveToIndex(self.startIndex)

	def getData(self):
		index = self.getSelectedIndex() if self.instance else self.startIndex
		return self.list[index][0][0] if 0 <= index < len(self.list) else None

	def allData(self):
		return [line[0][0] for line in self.list]


class MediaList(ListBase):
	"""Directories and files. Used instead of the FileList of enigma2, which differs between the images."""

	def __init__(self, directory, extensions, sortMode="0.0"):
		ListBase.__init__(self)
		self.extensions = extensions
		self.sortMode = sortMode
		self.directory = None
		self.found = None  # Path of the files while the result of a search is shown
		self.changeDirectory(directory if directory and isdir(directory) else None)

	def iconName(self, data):
		if data[1]:
			return "directory"
		extension = splitext(data[0])[1].lower()
		return next((name for extensions, name in ICON_NAMES if extension in extensions), "")

	def changeDirectory(self, directory, select=None):
		"""None: list of the drives"""
		self.found = None
		self.directory = join(normpath(directory), "") if directory else None
		if self.directory is None:
			drives = {}
			for partition in harddiskmanager.getMountedPartitions():
				if partition.mountpoint:
					drives.setdefault(join(normpath(partition.mountpoint), ""), partition.description or partition.mountpoint)
			drives.setdefault(sep, _("Internal flash"))
			entries = [((path, True, name), name) for path, name in sorted(drives.items(), key=lambda drive: drive[1].casefold())]
		else:
			isDrive = self.directory == sep or self.directory in self.mountPoints()
			entries = [((None, True, ""), f"<{_('List of storage devices')}>") if isDrive else ((join(dirname(normpath(self.directory)), ""), True, ""), f"<{_('Parent directory')}>")]
			directories, files = scanDirectory(self.directory, self.extensions, self.sortMode)
			entries += [(entry[:3], entry[2]) for entry in directories + files]
		index = next((index for index, entry in enumerate(entries) if select and entry[0][0] == select), 0)
		self.setEntries(entries, index)

	def mountPoints(self):
		return {join(normpath(partition.mountpoint), "") for partition in harddiskmanager.getMountedPartitions() if partition.mountpoint}

	def showFound(self, paths):
		entries = [((self.directory, True, ""), f"<{_('Close search')}>")]
		entries += [((path, False, basename(path)), f"{basename(path)}  ({basename(dirname(path))})") for path in paths]
		self.setEntries(entries, 1)
		self.found = paths

	def setSortMode(self, sortMode):
		if sortMode != self.sortMode:
			self.sortMode = sortMode
			self.refresh()

	def refresh(self):
		if self.found is not None:
			index = self.getSelectedIndex()
			self.showFound([path for path in self.found if isfile(path)])
			self.moveToIndex(min(index, len(self.list) - 1))
			return
		index = self.getSelectedIndex()
		current = self.getPath()
		self.changeDirectory(self.directory, current)
		if current and self.getPath() != current:  # Deleted: stay at this place
			self.moveToIndex(min(index, len(self.list) - 1))

	def isDirectory(self):
		data = self.getData()
		return bool(data and data[1])

	def isParent(self):  # Also the entries for the drives and for closing a search
		data = self.getData()
		return bool(data and data[1] and not data[2])

	def getPath(self):
		data = self.getData()
		return data[0] if data else None

	def getName(self):
		data = self.getData()
		return data[2] if data else ""

	def descend(self):
		if self.isDirectory():
			self.changeDirectory(self.getPath(), self.directory if self.isParent() else None)

	def files(self):
		return [data[0] for data in self.allData() if not data[1]]

	def selectPath(self, path):
		for index, data in enumerate(self.allData()):
			if data[0] == path:
				self.moveToIndex(index)
				return True
		return False


class PictureBox(Pixmap):
	"""Shows a picture file, scaled to the size of the widget. Without a file: the picture given in the skin."""

	def __init__(self, color="#ff000000"):  # Transparent
		Pixmap.__init__(self)
		self.color = color
		self.default = None
		self.path = None
		self.wanted = None
		self.shown = None  # (path, time) of the picture on the screen
		self.loader = ePicLoad()
		self.loader.PictureData.get().append(self.decoded)
		self.state = None
		self.decoding = False
		self.hide()

	def applySkin(self, desktop, screen):
		attributes = dict(self.skinAttributes or [])
		self.default = attributes.pop("pixmap", None)  # Loaded like a cover, it keeps its proportions.
		self.skinAttributes = list(attributes.items())
		result = Pixmap.applySkin(self, desktop, screen)
		size = self.instance.size()
		self.loader.setPara((size.width(), size.height(), 1, 1, False, 1, self.color, 1))
		self.showFile(self.wanted)
		return result

	def preWidgetRemove(self, _instance):
		if self.loader:
			self.loader.PictureData.get().remove(self.decoded)
			self.loader = None

	def showFile(self, path):
		self.wanted = path = path if path and isfile(path) else self.default
		if not self.instance or not self.loader or self.decoding:  # A running job is followed by the wanted picture.
			return
		state = (path, getmtime(path)) if path else None
		if state and state == self.shown:  # The cover of an MP3 file always has the same name.
			return
		self.shown = None
		if state and self.loader.startDecode(path) == 0:
			self.decoding = True
			self.path = path
			self.state = state
		else:
			self.notShown()

	def notShown(self):
		if self.wanted == self.default:
			self.clear()
		else:  # Damaged file
			self.showFile(None)

	def clear(self):
		self.instance.setPixmap(None)  # Frees the memory of the last picture.
		self.hide()

	def decoded(self, _info=None):
		self.decoding = False
		if not self.instance or not self.loader:
			return
		pixmap = self.loader.getData()  # Has to be fetched in any case, otherwise the next job is refused.
		if self.path != self.wanted:
			self.showFile(self.wanted)
		elif pixmap is not None:
			self.shown = self.state
			self.instance.setPixmap(pixmap)
			self.show()
		else:
			self.notShown()


class TileLoader:
	"""Loads the pictures of a page one after another: many at the same time would need too much memory."""

	def __init__(self, screen, width, height, show, cache=False, better=True, color="#ff000000", turn=True, thumbnails=False):
		self.show = show  # Called with number and picture, None if the file cannot be shown.
		self.thumbnails = thumbnails
		self.waiting = []
		self.page = 0
		self.job = None
		self.loader = ePicLoad()
		self.loader.PictureData.get().append(self.decoded)
		self.loader.setPara((width, height, 1, 1, int(cache), int(better), color, int(turn)))
		screen.onClose.append(self.stop)

	def load(self, jobs):  # (number, path)
		self.page += 1
		self.waiting = list(jobs)
		self.loadNext()

	def loadNext(self):
		while self.waiting and not self.job:
			number, path = self.waiting.pop(0)
			start = self.loader.getThumbnail if self.thumbnails else self.loader.startDecode
			if start(path) == 0:
				self.job = (self.page, number)
			else:
				self.show(number, None)

	def decoded(self, _info=None):
		if self.loader:
			pixmap = self.loader.getData()
			(page, number), self.job = self.job, None
			if page == self.page:
				self.show(number, pixmap)
			self.loadNext()

	def stop(self):
		self.loader.PictureData.get().remove(self.decoded)
		self.loader = None


class Downmix:
	"""Sound as stereo while music is playing, for receivers that offer it as a simple switch."""

	def __init__(self):
		self.changed = False
		try:
			if config.av.downmix_ac3.value is False:
				config.av.downmix_ac3.value = True
				self.changed = True
		except (AttributeError, KeyError):
			pass

	def restore(self):
		if self.changed:
			config.av.downmix_ac3.value = False
			self.changed = False


def deleteFile(path):
	"""Deletes the file, a video together with the files that belong to it. Returns the message of an error."""
	companions = []
	base, extension = splitext(path)
	if extension.lower() in VIDEO:
		companions = [path + suffix for suffix in (".ap", ".sc", ".cuts", ".meta", ".cutsr", ".gm")]
		try:
			names = listdir(dirname(path))
		except OSError:
			names = []
		others = [name for name in names if splitext(name)[0] == basename(base) and splitext(name)[1].lower() in VIDEO and name != basename(path)]
		if not others:  # Information and cover may also belong to a video with the same name and another extension.
			companions += [base + suffix for suffix in (".eit", ".jpg", ".txt")]
	try:
		remove(path)
	except OSError as err:
		return err.strerror or str(err)
	for companion in companions:
		if isfile(companion):
			try:
				remove(companion)
			except OSError as err:
				print(f"[BMediaCenter] Error: '{companion}' not deleted: {err}")
	return ""
