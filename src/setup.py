from re import search
from setuptools import setup
import setup_translate

pkg = 'Extensions.BMediaCenter'
with open('BMediaCenter/__init__.py', encoding='utf-8') as f:
    version = search(r'__version__ = "([^"]+)"', f.read()).group(1)  # The version is only kept there.

setup(name='enigma2-plugin-extensions-bmediacenter',
       version=version,
       description="Music, videos, pictures and web radio",
       package_dir={pkg: 'BMediaCenter'},
       packages=[pkg],
       package_data={pkg: ['*.png', '*.xml', 'icons/*.png', 'saver/*.jpg', 'skins/defaultHD/*.xml', 'skins/defaultHD/images/*.png', 'locale/*/LC_MESSAGES/*.mo']},
       cmdclass=setup_translate.cmdclass,  # for translation
      )
