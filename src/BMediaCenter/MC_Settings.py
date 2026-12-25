from os.path import dirname, isdir, isfile

from Components.ActionMap import HelpableActionMap
from Components.config import config
from Components.Console import Console
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup

from . import PluginLanguageDomain, _, __version__
from .common import AUDIO, DJMOUNT, PLAYLIST, MediaList


class MC_Setup(Setup):
	"""The settings of one part, from setup.xml. All use the screen MC_Setup of the plugin."""

	def __init__(self, session, key):
		Setup.__init__(self, session, key, "Extensions/BMediaCenter", PluginLanguageDomain)
		self.skinName = ["MC_Setup", "Setup"]
		self["infotext"] = StaticText("")


class MC_Settings(MC_Setup):
	def __init__(self, session):
		MC_Setup.__init__(self, session, "MC_Settings")
		self["infotext"] = StaticText(_("About"))
		self["infoActions"] = HelpableActionMap(self, ["InfoActions"], {
			"info": (self.keyInfo, _("Information about the plugin"))
		}, prio=-1)

	def keyInfo(self):
		self.session.open(MC_About)

	def keySave(self):
		general = config.plugins.mc_globalsettings
		if general.pin.value and not config.ParentalControl.servicepin[0].value:
			general.pin.value = False
			self["config"].invalidateCurrent()
			self.session.open(MessageBox, _("No PIN is set in the parental control of the receiver. Please set one there first."), MessageBox.TYPE_ERROR)
			return
		if general.upnp_enable.value and not isfile(DJMOUNT):
			self.session.openWithCallback(self.installConfirmed, MessageBox, _("The program djmount is needed for UPnP. Install it now?"))
			return
		MC_Setup.keySave(self)

	def installConfirmed(self, answer):
		if answer:
			self.message = self.session.open(MessageBox, _("Please wait..."), MessageBox.TYPE_INFO, enable_input=False)
			self.console = Console()
			self.console.ePopen("opkg update && opkg install djmount", self.installed)
		else:
			config.plugins.mc_globalsettings.upnp_enable.value = False
			MC_Setup.keySave(self)

	def installed(self, _result, _code, _args=None):
		self.message.close()
		if isfile(DJMOUNT):
			MC_Setup.keySave(self)
		else:
			config.plugins.mc_globalsettings.upnp_enable.value = False
			self.session.openWithCallback(lambda _answer: MC_Setup.keySave(self), MessageBox, _("The installation failed. UPnP stays off."), MessageBox.TYPE_ERROR)


class MC_PicSetup(MC_Setup):
	def __init__(self, session):
		MC_Setup.__init__(self, session, "MC_PicSetup")

	def keySelect(self):
		if self.getCurrentItem() is config.plugins.mc_pp.music:
			self.session.openWithCallback(self.musicSelected, MC_SelectMusic, config.plugins.mc_pp.music.value)
		else:
			MC_Setup.keySelect(self)

	def musicSelected(self, path=None):
		if path:
			config.plugins.mc_pp.music.value = path
			self["config"].invalidateCurrent()


class MC_About(Screen, HelpableScreen):
	def __init__(self, session):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("About BMediaCenter"))
		lines = (
			(_("Version"), __version__),
			(_("License"), "GNU GPL 3"),
			("", ""),
			(_("Authors"), "Bonkel (HDMU), OE-Alliance"),
			(_("Contributors"), "Captain, jbleyel, stein17, Mr.Servo, Masta2002"),
			(_("Skin"), "stein17"),
			("", ""),
			(_("Web radio"), "radio-browser.info"),
			(_("Lyrics"), "lrclib.net"),
			(_("Cover"), "iTunes, Deezer"),
			(_("Movies and series"), "TMDB (themoviedb.org)"),
			(_("Source code"), "github.com/oe-alliance-plugins/BMediaCenter"),
			("", ""),
			("", _("This plugin uses the TMDB API but is not endorsed or certified by TMDB."))  # The last one, it may need two lines.
		)
		self["header"] = StaticText(_("About BMediaCenter"))
		self["names"] = StaticText("\n".join(name for name, _value in lines))
		self["values"] = StaticText("\n".join(value for _name, value in lines))
		self["key_red"] = StaticText(_("Close"))
		self["actions"] = HelpableActionMap(self, ["OkCancelActions", "ColorActions", "InfoActions"], {
			"ok": (self.close, _("Close")),
			"info": (self.close, _("Close")),
			"cancel": (self.close, _("Close")),
			"red": (self.close, _("Close"))
		}, prio=-1)


class MC_SelectMusic(Screen, HelpableScreen):
	"""Selects the music for the slide show, closes with its path or None."""

	def __init__(self, session, current=""):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_("Select music"))
		self["header"] = StaticText(_("Select music"))
		start = current if isfile(current) else config.plugins.mc_ap.lastDir.value
		filelist = self["filelist"] = MediaList(None, AUDIO | PLAYLIST)
		filelist.changeDirectory(dirname(start) if isdir(dirname(start)) else None, start)
		self["currentfolder"] = Label(filelist.directory or "")
		self["actions"] = HelpableActionMap(self, ["MC_MediaActions"], {
			"ok": (self.keyOk, _("Select")),
			"cancel": (self.keyCancel, _("Close")),
			"up": (filelist.moveUp, _("Move up")),
			"down": (filelist.moveDown, _("Move down")),
			"left": (filelist.pageUp, _("One page up")),
			"right": (filelist.pageDown, _("One page down"))
		}, prio=-1)

	def keyOk(self):
		if self["filelist"].isDirectory():
			self["filelist"].descend()
			self["currentfolder"].setText(self["filelist"].directory or "")
		elif self["filelist"].getPath():
			self.close(self["filelist"].getPath())

	def keyCancel(self):
		self.close(None)
