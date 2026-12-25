# Loaded at the start of enigma2: translation and the two settings plugin.py needs. Everything else is loaded on demand.
from gettext import bindtextdomain, dgettext, dngettext, gettext, translation
from os.path import join

from Components.config import ConfigSubsection, ConfigYesNo, config
from Components.Language import language
from Tools.Directories import SCOPE_PLUGINS, resolveFilename

__version__ = "1.1"

PluginLanguageDomain = "BMediaCenter"
PLUGINPATH = resolveFilename(SCOPE_PLUGINS, f"Extensions/{PluginLanguageDomain}/")

config.plugins.mc_globalsettings = ConfigSubsection()
config.plugins.mc_globalsettings.showinmainmenu = ConfigYesNo(default=True)
config.plugins.mc_globalsettings.showinextmenu = ConfigYesNo(default=False)


def localeInit():
	bindtextdomain(PluginLanguageDomain, join(PLUGINPATH, "locale"))


def pluginCatalog():
	# The plugin's own catalogue for the current language ({} without one); gettext caches the file.
	return getattr(translation(PluginLanguageDomain, join(PLUGINPATH, "locale"), fallback=True), "_catalog", {})


def _(txt):
	t = dgettext(PluginLanguageDomain, txt)
	if t == txt and txt not in pluginCatalog():
		# Only strings the plugin does not translate fall back to enigma2's catalogue: a translation
		# equal to the English text must not become enigma2's own one.
		t = gettext(txt)
	return t


def ngettext(singular, plural, n):
	return dngettext(PluginLanguageDomain, singular, plural, n)


localeInit()
language.addCallback(localeInit)
