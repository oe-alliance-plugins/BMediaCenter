# The settings of all parts, loaded when the plugin is opened.
from os import listdir
from os.path import isdir, join

from Components.config import ConfigEnableDisable, ConfigInteger, ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo, config
from Tools.Directories import SCOPE_MEDIA, resolveFilename

from . import _

SORT_CHOICES = [
	("0.0", _("Name ascending")),
	("0.1", _("Name descending")),
	("1.0", _("Date ascending")),
	("1.1", _("Date descending")),
	("2.0", _("Size ascending")),
	("2.1", _("Size descending"))
]
COLOR_CHOICES = [
	("#00000000", _("black")),
	("#009eb9ff", _("blue")),
	("#00ff5a51", _("red")),
	("#00ffe875", _("yellow")),
	("#0038FF48", _("green"))
]
SAVER_ROOT = "/hdd/saver/"


def saverChoices():
	choices = [("default", _("Pictures of the plugin")), ("cover", _("Cover of the title"))]
	try:
		choices += [(join(SAVER_ROOT, name, ""), name) for name in sorted(listdir(SAVER_ROOT)) if isdir(join(SAVER_ROOT, name))]
	except OSError:
		pass
	return choices


mediaDir = resolveFilename(SCOPE_MEDIA)

general = config.plugins.mc_globalsettings
general.upnp_enable = ConfigYesNo(default=False)
general.pin = ConfigYesNo(default=False)

config.plugins.mc_ap = ConfigSubsection()
config.plugins.mc_ap.showJpg = ConfigYesNo(default=True)
config.plugins.mc_ap.jpg_delay = ConfigInteger(default=10, limits=(5, 999))
config.plugins.mc_ap.whichjpg = ConfigSelection(default="default", choices=saverChoices())
config.plugins.mc_ap.repeat = ConfigSelection(default="off", choices=[("off", _("off")), ("single", _("One title")), ("all", _("All titles"))])
config.plugins.mc_ap.shuffle = ConfigYesNo(default=False)
config.plugins.mc_ap.onlinecover = ConfigYesNo(default=True)
config.plugins.mc_ap.onlinelyrics = ConfigYesNo(default=True)
config.plugins.mc_ap.lastDir = ConfigText(default=mediaDir)
config.plugins.mc_ap_sortmode = ConfigSelection(default="0.0", choices=SORT_CHOICES)

config.plugins.mc_vp = ConfigSubsection()
config.plugins.mc_vp.dvd = ConfigSelection(default="dvd", choices=[("dvd", _("DVD with menu")), ("movie", _("Movie"))])
config.plugins.mc_vp.lastDir = ConfigText(default=mediaDir)
config.plugins.mc_vp.themoviedb_coversize = ConfigSelection(default="w500", choices=[("w185", _("small")), ("w500", _("medium")), ("original", _("Original"))])
config.plugins.mc_vp.continuous = ConfigYesNo(default=False)
config.plugins.mc_vp.history = ConfigYesNo(default=True)
config.plugins.mc_vp_sortmode = ConfigSelection(default="0.0", choices=SORT_CHOICES)

config.plugins.mc_pp = ConfigSubsection()
config.plugins.mc_pp.slidetime = ConfigInteger(default=10, limits=(5, 60))
config.plugins.mc_pp.resize = ConfigSelection(default="0", choices=[("0", _("simple")), ("1", _("better"))])
config.plugins.mc_pp.cache = ConfigEnableDisable(default=True)
config.plugins.mc_pp.lastDir = ConfigText(default=mediaDir)
config.plugins.mc_pp.rotate = ConfigSelection(default="2", choices=[("0", _("none")), ("2", _("by Exif"))])
config.plugins.mc_pp.ThumbWidth = ConfigInteger(default=145, limits=(80, 600))
config.plugins.mc_pp.ThumbHeight = ConfigInteger(default=120, limits=(80, 400))
config.plugins.mc_pp.bgcolor = ConfigSelection(default="#00000000", choices=COLOR_CHOICES)
config.plugins.mc_pp.textcolor = ConfigSelection(default="#0038FF48", choices=COLOR_CHOICES)
config.plugins.mc_pp.framesize = ConfigInteger(default=30, limits=(0, 99))
config.plugins.mc_pp.infoline = ConfigEnableDisable(default=True)
config.plugins.mc_pp.loop = ConfigEnableDisable(default=True)
config.plugins.mc_pp.music = ConfigText(default=mediaDir)
config.plugins.mc_pp.musicenable = ConfigEnableDisable(default=False)
config.plugins.mc_pp_sortmode = ConfigSelection(default="0.0", choices=SORT_CHOICES)

config.plugins.mc_radio = ConfigSubsection()
config.plugins.mc_radio.country = ConfigText(default="")
