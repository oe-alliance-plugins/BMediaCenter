from os import makedirs
from os.path import isfile, ismount

from Components.ActionMap import HelpableActionMap
from Components.Console import Console
from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Screens.ParentalControlSetup import ProtectedScreen
from Screens.Screen import Screen

from . import _
from .common import DJMOUNT, IMAGES, clearTempDir, createTempDir, loadPluginSkin

UPNP_DIR = "/media/upnp"
ALPHA = "/proc/stb/video/alpha"


def openAudio(session):
	from .MC_AudioPlayer import MC_AudioPlayer
	session.open(MC_AudioPlayer)


def openVideo(session):
	from .MC_VideoPlayer import MC_VideoPlayer
	session.open(MC_VideoPlayer)


def openPictures(session):
	from .MC_PictureViewer import MC_PictureViewer
	session.open(MC_PictureViewer)


def openRadio(session):
	from .MC_WebRadio import MC_WebRadio
	session.open(MC_WebRadio)


def openSettings(session):
	from .MC_Settings import MC_Settings
	session.open(MC_Settings)


class DMC_MainMenu(Screen, HelpableScreen, ProtectedScreen):
	def __init__(self, session):
		loadPluginSkin()
		createTempDir()
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		ProtectedScreen.__init__(self)
		self.setTitle("Media Center")
		self.entries = (
			(_("My Music"), "Music", openAudio),
			(_("My Videos"), "Video", openVideo),
			(_("My Pictures"), "Picture", openPictures),
			(_("Web Radio"), "Radio", openRadio),
			(_("Settings"), "Settings", openSettings)
		)
		self.index = 0
		self["text"] = Label()
		self["left"] = Pixmap()
		self["middle"] = Pixmap()
		self["right"] = Pixmap()
		self["actions"] = HelpableActionMap(self, ["OkCancelActions", "DirectionActions"], {
			"cancel": (self.close, _("Close the media center")),
			"ok": (self.keyOk, _("Open the selected part")),
			"left": (self.previous, _("Previous part")),
			"right": (self.next, _("Next part")),
			"up": (self.previous, _("Previous part")),
			"down": (self.next, _("Next part"))
		}, prio=-1)
		self.oldService = self.session.nav.getCurrentlyPlayingServiceReference()
		self.session.nav.stopService()
		self.oldAlpha = self.setAlpha("255")
		self.onLayoutFinish.append(self.update)
		self.onClose.append(self.restore)
		self.mounted = False
		if config.plugins.mc_globalsettings.upnp_enable.value and isfile(DJMOUNT) and not ismount(UPNP_DIR):
			try:
				makedirs(UPNP_DIR, exist_ok=True)
				Console().ePopen(f"{DJMOUNT} {UPNP_DIR}")
				self.mounted = True
			except OSError as err:
				print(f"[BMediaCenter] Error: '{UPNP_DIR}' not created: {err}")

	def isProtected(self):
		return config.plugins.mc_globalsettings.pin.value and bool(config.ParentalControl.servicepin[0].value)

	def setAlpha(self, value):
		"""Transparency of the menus: pictures and covers would shine through. Returns the old value."""
		try:
			with open(ALPHA) as f:
				old = f.read().strip()
			with open(ALPHA, "w") as f:
				f.write(value)
			return old
		except OSError:
			return None

	def next(self):
		self.index = (self.index + 1) % len(self.entries)
		self.update()

	def previous(self):
		self.index = (self.index - 1) % len(self.entries)
		self.update()

	def update(self):
		count = len(self.entries)
		self["text"].setText(self.entries[self.index][0])
		self["left"].instance.setPixmapFromFile(f"{IMAGES}MenuIcon{self.entries[(self.index - 1) % count][1]}sw.png")
		self["middle"].instance.setPixmapFromFile(f"{IMAGES}MenuIcon{self.entries[self.index][1]}.png")
		self["right"].instance.setPixmapFromFile(f"{IMAGES}MenuIcon{self.entries[(self.index + 1) % count][1]}sw.png")

	def keyOk(self):
		try:
			self.entries[self.index][2](self.session)
		except ImportError as err:  # A module missing in the image: the other parts still work.
			print(f"[BMediaCenter] Error: {err}")
			self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

	def restore(self):
		if self.oldAlpha is not None:
			self.setAlpha(self.oldAlpha)
		if self.mounted:  # Not the one of another plugin.
			Console().ePopen(f"umount {UPNP_DIR}")
		clearTempDir()
		self.session.nav.playService(self.oldService)
