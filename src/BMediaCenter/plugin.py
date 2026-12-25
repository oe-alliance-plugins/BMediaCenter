# Loaded at the start of enigma2: only the menu entries. The screens are loaded when the plugin is opened.
from Components.config import config
from Plugins.Plugin import PluginDescriptor

from . import _

PNAME = "Media Center"


def __getattr__(name):
	if name == "DMC_MainMenu":  # Imported from here by the InfoBar of enigma2 (key for the media center).
		from .MC_MainMenu import DMC_MainMenu
		return DMC_MainMenu
	raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def main(session, **kwargs):
	from .MC_MainMenu import DMC_MainMenu
	session.open(DMC_MainMenu)


def menu(menuid, **kwargs):
	return [(PNAME, main, "dmc_mainmenu", 44)] if menuid == "mainmenu" else []


def Plugins(**kwargs):
	description = _("Music, videos, pictures and web radio")
	plugins = [PluginDescriptor(name=PNAME, description=description, icon="plugin.png", where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main)]
	if config.plugins.mc_globalsettings.showinmainmenu.value:
		plugins.append(PluginDescriptor(name=PNAME, description=description, where=PluginDescriptor.WHERE_MENU, fnc=menu))
	if config.plugins.mc_globalsettings.showinextmenu.value:
		plugins.append(PluginDescriptor(name=PNAME, description=description, icon="plugin.png", where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main))
	return plugins
