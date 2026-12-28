from os.path import isfile, join, splitext

from enigma import ePicLoad, eTimer, getDesktop, iPlayableService

from Components.ActionMap import HelpableActionMap
from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.ServiceEventTracker import ServiceEventTracker
from Components.Sources.StaticText import StaticText
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import _
from .common import PICTURE, PLAYLIST, TMPDIR, MediaList, PictureBox, TileLoader, deleteFile, downloads, localFile, scale, serviceReference, titleOf
from .playqueue import PlayQueue
from .servers import network
from .tags import rotatedCopy
from .upnp import isRemote

JPEG_FILES = (".jpg", ".jpeg", ".jpe")
EXIF_FILES = (*JPEG_FILES, ".png")
EXIF_NAMES = (  # The order of ePicLoad.getInfo(), without the name of the file. None is not shown.
	_("Exif version"), _("Camera"), _("Model"), _("Date / time"), _("Size"), _("Flash"), _("Orientation"), _("Comment"), _("Metering"), _("Exposure program"), _("Light source"),
	None, "ISO", None, None, None, None, _("Exposure time"), _("Exposure bias"), _("Distance"), None, _("Aperture")
)


def exifLines(path):
	"""List of (name, value)"""
	values = ePicLoad().getInfo(path) if splitext(path)[1].lower() in EXIF_FILES else ()
	if not values or len(values) <= len(EXIF_NAMES):  # Shorter without Exif data
		return []
	return [(name, exifValue(value)) for name, value in zip(EXIF_NAMES, values[1:]) if name and exifValue(value)]


def exifValue(value):
	"""Without needless zeros, empty if the camera has not set it"""
	number, separator, unit = str(value or "").strip().partition(" ")
	point = "," if "," in number else "."  # Depends on the language of enigma2.
	plain = number.replace(",", ".")
	if plain.lstrip("-").replace(".", "", 1).isdecimal():
		plain = f"{float(plain):g}"
		return "" if plain in ("0", "-0") else f"{plain.replace('.', point)}{separator}{unit}"
	return f"{number}{separator}{unit}"


class PictureMusic:
	"""The music of a slide show: one title again and again or a playlist."""

	def __init__(self, screen):
		self.nav = screen.session.nav
		self.queue = PlayQueue()
		self.queue.repeat = "all"
		self.running = False
		self.eventTracker = ServiceEventTracker(screen=screen, eventmap={iPlayableService.evEOF: self.ended})
		screen.onClose.append(self.stop)

	def start(self):
		from .MC_AudioPlayer import loadPlaylist, toEntry
		path = config.plugins.mc_pp.music.value
		if config.plugins.mc_pp.musicenable.value and isfile(path) and not self.running:
			self.queue.set(loadPlaylist(path) if splitext(path)[1].lower() in PLAYLIST else [toEntry(path)])
			self.play()

	def play(self):
		if self.queue.current:
			self.running = True
			self.nav.stopService()
			self.nav.playService(serviceReference(self.queue.current.path))

	def ended(self):
		if self.running and self.queue.finished():
			self.play()

	def stop(self):
		if self.running:
			self.running = False
			self.nav.stopService()


class MC_PictureViewer(Screen, HelpableScreen):
	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("Picture Viewer"))
		self["header"] = StaticText(_("Picture Viewer"))
		self["filelist"] = MediaList(config.plugins.mc_pp.lastDir.value, PICTURE, config.plugins.mc_pp_sortmode.value, self)
		self["currentfolder"] = Label()
		self["thumbnail"] = PictureBox()
		for key, text in (("red", _("Delete")), ("green", _("Slide show")), ("yellow", _("Thumbnails")), ("blue", _("Settings")), ("info", _("Exif"))):
			self[f"key_{key}"] = StaticText(text)
		self.timer = eTimer()
		self.timer.callback.append(self.showThumbnail)
		filelist = self["filelist"]
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Show the picture or open the folder")),
			"cancel": (self.close, _("Close the picture viewer")),
			"up": (filelist.moveUp, _("Move up")),
			"down": (filelist.moveDown, _("Move down")),
			"left": (filelist.pageUp, _("One page up")),
			"right": (filelist.pageDown, _("One page down")),
			"info": (self.keyInfo, _("Show the Exif data")),
			"red": (self.keyDelete, _("Delete the picture")),
			"green": (self.keySlideShow, _("Start the slide show")),
			"playpause": (self.keySlideShow, _("Start the slide show")),
			"yellow": (self.keyThumbnails, _("Show the thumbnails")),
			"blue": (self.keySettings, _("Open the settings")),
			"menu": (self.keySettings, _("Open the settings"))
		}, prio=-1)
		filelist.onSelectionChanged.append(lambda: self.timer.start(300, True))
		self.onLayoutFinish.append(self.showFolder)
		self.onClose.append(self.finished)

	def finished(self):
		self.timer.stop()
		self["filelist"].saveDirectory(config.plugins.mc_pp.lastDir)

	def showFolder(self):
		self["currentfolder"].setText(self["filelist"].location())
		self.timer.start(300, True)

	def selectedPicture(self):
		return None if self["filelist"].isDirectory() else self["filelist"].getPath()

	def showThumbnail(self):
		self["thumbnail"].showFile(self.selectedPicture())

	def keyOk(self):
		if self["filelist"].isDirectory():
			self["filelist"].descend()
			self.showFolder()
		else:
			self.showPictures(False)

	def showPictures(self, slideShow):
		files = self["filelist"].files()
		if files:
			path = self.selectedPicture()
			self.session.openWithCallback(self.returned, MC_PicView, files, files.index(path) if path in files else 0, slideShow)

	def keySlideShow(self):
		self.showPictures(True)

	def keyThumbnails(self):
		files = self["filelist"].files()
		if files:
			path = self.selectedPicture()
			self.session.openWithCallback(self.returned, MC_PicThumbViewer, files, files.index(path) if path in files else 0)

	def returned(self, path=None):
		if path:
			self["filelist"].selectPath(path)

	def keyInfo(self):
		if self.selectedPicture():
			self.session.open(MC_PicExif, self.selectedPicture())

	def keyDelete(self):
		path = self.selectedPicture()
		if isRemote(path):
			self.session.open(MessageBox, _("Files of a media server cannot be deleted."), MessageBox.TYPE_INFO, timeout=4)
		elif path:
			self.session.openWithCallback(lambda answer: answer and self.delete(path), MessageBox, f"{_('Do you really want to delete this file?')}\n{path}", MessageBox.TYPE_YESNO, default=False)

	def delete(self, path):
		error = deleteFile(path)
		if error:
			self.session.open(MessageBox, f"{_('The file was not deleted.')}\n{error}", MessageBox.TYPE_ERROR)
		else:
			self["filelist"].refresh()
			self.showFolder()

	def keySettings(self):
		from .MC_Settings import MC_PicSetup
		self.session.openWithCallback(self.settingsClosed, MC_PicSetup)

	def settingsClosed(self, *_args):
		self["filelist"].setSortMode(config.plugins.mc_pp_sortmode.value)


class MC_PicThumbViewer(Screen, HelpableScreen):
	def __init__(self, session, files, index):
		self.files = files
		self.index = index
		pictures = config.plugins.mc_pp
		self.width, self.height = scale(pictures.ThumbWidth.value), scale(pictures.ThumbHeight.value)
		left, top, right, bottom = scale(40), scale(130), scale(1880), scale(980)
		textHeight, space, border = scale(34), scale(20), scale(6)
		self.border = border
		self.columns = max(1, (right - left + space) // (self.width + space))
		self.rows = max(1, (bottom - top + space) // (self.height + textHeight + space))
		self.count = self.columns * self.rows
		left += (right - left + space - self.columns * (self.width + space)) // 2
		color, textColor = pictures.bgcolor.value, pictures.textcolor.value
		screen = [
			f'<screen name="MC_PicThumbViewer" position="0,0" size="{getDesktop(0).size().width()},{getDesktop(0).size().height()}" flags="wfNoBorder" backgroundColor="{color}">',
			f'<widget name="currentfolder" position="{left},{scale(30)}" size="{scale(1700)},{scale(50)}" font="Regular;{scale(32)}" valign="center" foregroundColor="{textColor}" backgroundColor="{color}" />',
			f'<widget name="frame" position="0,0" size="{self.width + 2 * border},{self.height + 2 * border}" backgroundColor="{textColor}" zPosition="1" />'
		]
		self.places = []
		for number in range(self.count):
			row, column = divmod(number, self.columns)
			x, y = left + column * (self.width + space), top + row * (self.height + textHeight + space)
			self.places.append((x, y))
			screen.append(f'<widget name="thumb{number}" position="{x},{y}" size="{self.width},{self.height}" zPosition="2" />')
			screen.append(f'<widget name="name{number}" position="{x},{y + self.height + border}" size="{self.width},{textHeight - border}" font="Regular;{scale(20)}" halign="center" noWrap="1" foregroundColor="{textColor}" backgroundColor="{color}" />')
		screen.append("</screen>")
		self.skin = "\n".join(screen)
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skinName = "MC_PicThumbViewerOwn"  # Not in any skin: the one above depends on the settings.
		self.setTitle(_("Picture Viewer"))
		self["currentfolder"] = Label()
		self["frame"] = Label()
		for number in range(self.count):
			self[f"thumb{number}"] = Pixmap()
			self[f"name{number}"] = Label()
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Show the picture")),
			"cancel": (self.keyCancel, _("Back to the list")),
			"yellow": (self.keyCancel, _("Back to the list")),
			"left": (lambda: self.move(-1), _("Previous picture")),
			"right": (lambda: self.move(1), _("Next picture")),
			"up": (lambda: self.move(-self.columns), _("Move up")),
			"down": (lambda: self.move(self.columns), _("Move down")),
			"channelup": (lambda: self.move(-self.count), _("One page up")),
			"channeldown": (lambda: self.move(self.count), _("One page down")),
			"green": (self.keySlideShow, _("Start the slide show")),
			"playpause": (self.keySlideShow, _("Start the slide show")),
			"info": (lambda: self.session.open(MC_PicExif, self.files[self.index]), _("Show the Exif data"))
		}, prio=-1)
		self.page = None
		self.loader = TileLoader(self, self.width, self.height, self.showTile, pictures.cache.value, pictures.resize.value != "0", color, pictures.rotate.value != "0", True)
		self.onLayoutFinish.append(self.update)

	def showTile(self, number, pixmap):
		if pixmap:
			self[f"thumb{number}"].instance.setPixmap(pixmap)
			self[f"thumb{number}"].show()

	def move(self, step):
		if abs(step) == 1:
			self.index = (self.index + step) % len(self.files)
		else:
			self.index = min(max(self.index + step, 0), len(self.files) - 1)
		self.update()

	def update(self):
		page, place = divmod(self.index, self.count)
		if page != self.page:
			self.page = page
			files = self.files[page * self.count:(page + 1) * self.count]
			for number in range(self.count):
				self[f"thumb{number}"].hide()
				self[f"name{number}"].setText(titleOf(files[number]) if number < len(files) else "")
			self.loader.load(enumerate([network.cover(path) or path for path in files]))
		path = self.files[self.index]
		x, y = self.places[place]
		self["frame"].move(x - self.border, y - self.border)
		self["currentfolder"].setText(f"{self.index + 1} / {len(self.files)}   {titleOf(path) if isRemote(path) else path}")

	def keyOk(self, slideShow=False):
		self.session.openWithCallback(self.returned, MC_PicView, self.files, self.index, slideShow)

	def keySlideShow(self):
		self.keyOk(True)

	def returned(self, path=None):
		if path in self.files:
			self.index = self.files.index(path)
			self.update()

	def keyCancel(self):
		self.close(self.files[self.index])


class MC_PicView(Screen, HelpableScreen):
	"""One picture in full size. The next one is loaded in advance."""

	def __init__(self, session, files, index, slideShow=False):
		self.files = files
		self.index = index
		pictures = config.plugins.mc_pp
		desktop = getDesktop(0).size()
		frame = scale(pictures.framesize.value)
		self.width, self.height = desktop.width() - 2 * frame, desktop.height() - 2 * frame
		color, textColor = pictures.bgcolor.value, pictures.textcolor.value
		line = f'position="{frame + scale(60)},{frame + scale(8)}" size="{self.width - scale(70)},{scale(40)}" font="Regular;{scale(28)}"'
		self.skin = f"""<screen name="MC_PicView" position="0,0" size="{desktop.width()},{desktop.height()}" flags="wfNoBorder" backgroundColor="{color}">
			<widget name="picture" position="{frame},{frame}" size="{self.width},{self.height}" zPosition="1" />
			<widget name="state" position="{frame + scale(10)},{frame + scale(8)}" size="{scale(45)},{scale(40)}" font="Regular;{scale(28)}" valign="center" foregroundColor="{textColor}" backgroundColor="{color}" zPosition="2" transparent="1" />
			<widget name="file" {line} valign="center" noWrap="1" foregroundColor="{textColor}" backgroundColor="{color}" zPosition="2" transparent="1" />
		</screen>"""
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skinName = "MC_PicViewOwn"
		self.setTitle(_("Picture Viewer"))
		self["picture"] = Pixmap()
		self["state"] = Label("")
		self["file"] = Label("")
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"cancel": (self.keyCancel, _("Close")),
			"stop": (self.keyCancel, _("Close")),
			"ok": (self.keySlideShow, _("Start or stop the slide show")),
			"playpause": (self.keySlideShow, _("Start or stop the slide show")),
			"green": (self.keySlideShow, _("Start or stop the slide show")),
			"left": (self.previous, _("Previous picture")),
			"right": (self.next, _("Next picture")),
			"previous": (self.previous, _("Previous picture")),
			"next": (self.next, _("Next picture")),
			"yellow": (self.keyRotate, _("Turn the picture to the right")),
			"info": (self.keyInfo, _("Show the Exif data"))
		}, prio=-1)
		self.turns = {}  # Only for this view, the files are not changed.
		self.slideShow = slideShow
		self.music = PictureMusic(self)
		self.ready = None  # (index, turns, picture)
		self.job = None  # (index, turns)
		self.decoding = False
		self.shownIndex = None
		self.failed = 0
		self.loader = ePicLoad()
		self.loader.PictureData.get().append(self.decoded)
		self.loader.setPara((self.width, self.height, 1, 1, 0, int(pictures.resize.value), color, int(pictures.rotate.value != "0")))
		self.timer = eTimer()
		self.timer.callback.append(self.slide)
		self.onLayoutFinish.append(self.start)
		self.onClose.append(self.finished)

	def start(self):
		if self.slideShow:
			self.music.start()
		self.showState()
		self.request(self.index)

	def finished(self):
		self.timer.stop()
		self.loader.PictureData.get().remove(self.decoded)
		self.loader = None

	# Loading

	def request(self, index):
		"""Shows the picture as soon as it is loaded."""
		self.index = index % len(self.files)
		turns = self.turns.get(self.index, 0)
		if self.ready and self.ready[:2] == (self.index, turns):
			self.display()
		elif not self.decoding:  # Do not wait for another picture that is still being loaded from a server.
			self.load(self.index)

	def load(self, index):
		self.job = (index, self.turns.get(index, 0))
		if isRemote(self.files[index]):
			if index == self.index and not localFile(self.files[index]):
				self["file"].setText(_("Please wait..."))
			downloads.load(self.files[index], self.loaded)
		else:
			self.decode(self.files[index])

	def loaded(self, address, path):
		if self.loader and self.job and not self.decoding and self.files[self.job[0]] == address:
			if path:
				self.decode(path)
			else:
				self.done(None)

	def decode(self, path):
		turns = self.job[1]
		if turns:
			try:
				copy = join(TMPDIR, "turned.jpg")
				if rotatedCopy(path, copy, turns, config.plugins.mc_pp.rotate.value != "0"):
					path = copy
			except OSError as err:
				print(f"[BMediaCenter] Error: '{path}' not turned: {err}")
		self.loader.setPara((self.width, self.height, 1, 1, 0, int(config.plugins.mc_pp.resize.value), config.plugins.mc_pp.bgcolor.value, int(turns or config.plugins.mc_pp.rotate.value != "0")))
		self.decoding = self.loader.startDecode(path) == 0
		if not self.decoding:
			self.done(None)

	def decoded(self, _info=None):
		if self.loader:
			self.decoding = False
			self.done(self.loader.getData())

	def done(self, picture):
		job, self.job = self.job, None
		if not job:
			return
		self.ready = (*job, picture)
		if job[0] == self.index and self.shownIndex != (self.index, self.turns.get(self.index, 0)):
			if job[1] == self.turns.get(self.index, 0):
				self.display()
			else:
				self.load(self.index)
		elif self.shownIndex != (self.index, self.turns.get(self.index, 0)):
			self.load(self.index)

	def display(self):
		picture = self.ready[2]
		self.shownIndex = self.ready[:2]
		self.ready = None
		if picture is not None:
			self["picture"].instance.setPixmap(picture)
			self["picture"].show()
			self.failed = 0
		else:
			self["picture"].hide()
			self.failed += 1
		name = f"{self.index + 1} / {len(self.files)}   {titleOf(self.files[self.index])}"
		if picture is None:
			name = f"{name}   {_('This picture cannot be shown.')}"
		self["file"].setText(name if picture is None or config.plugins.mc_pp.infoline.value else "")
		self.setTitle(titleOf(self.files[self.index]))
		self.startTimer()
		following = (self.index + 1) % len(self.files)
		if following != self.index and not self.job:
			self.load(following)

	# Slide show

	def startTimer(self):
		if self.slideShow and self.failed < len(self.files):
			self.timer.start(config.plugins.mc_pp.slidetime.value * 1000 if not self.failed else 1000, True)
		else:
			self.timer.stop()

	def slide(self):
		if self.index == len(self.files) - 1 and not config.plugins.mc_pp.loop.value:
			self.keySlideShow()
		else:
			self.next()

	def showState(self):
		self["state"].setText("▶" if self.slideShow and config.plugins.mc_pp.infoline.value else "")

	def keySlideShow(self):
		self.slideShow = not self.slideShow
		if self.slideShow:
			self.music.start()
		else:
			self.music.stop()
		self.showState()
		self.startTimer()

	def next(self):
		self.request(self.index + 1)

	def previous(self):
		self.request(self.index - 1)

	def keyRotate(self):
		if splitext(localFile(self.files[self.index]) or "")[1].lower() not in JPEG_FILES:
			self["file"].setText(_("Only JPEG pictures can be turned."))
			return
		self.turns[self.index] = (self.turns.get(self.index, 0) + 1) % 4
		self.request(self.index)

	def keyInfo(self):
		self.timer.stop()
		self.session.openWithCallback(lambda *_args: self.startTimer(), MC_PicExif, self.files[self.index])

	def keyCancel(self):
		self.close(self.files[self.index])


class MC_PicExif(Screen, HelpableScreen):
	def __init__(self, session, path):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.path = path
		self.setTitle(titleOf(path))
		self["header"] = StaticText(_("Exif"))
		self["currentfolder"] = Label(titleOf(path) if isRemote(path) else path)
		self["names"] = Label()
		self["values"] = Label()
		self["thumbnail"] = PictureBox()
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"cancel": (self.close, _("Close")),
			"ok": (self.close, _("Close")),
			"info": (self.close, _("Close")),
			"red": (self.close, _("Close"))
		}, prio=-1)
		self.onLayoutFinish.append(self.showData)

	def showData(self):
		self["thumbnail"].showFile(self.path)
		path = localFile(self.path)
		if path:
			self.showLines(path)
		else:
			downloads.load(self.path, self.loaded)

	def loaded(self, _address, path):
		if not getattr(self, "isClosed", False):
			self.showLines(path)

	def showLines(self, path):
		lines = exifLines(path) if path else []
		self["names"].setText("\n".join(name for name, _value in lines) if lines else _("This picture has no Exif data."))
		self["values"].setText("\n".join(value for _name, value in lines))
