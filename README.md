

# <p align="center">BMediaCenter Plugin for Enigma2 (E²)</p>

<p align="center">
  <a href="https://github.com/oe-alliance-plugins/BMediaCenter"><img alt="Repository size" src="https://img.shields.io/github/repo-size/oe-alliance-plugins/BMediaCenter.svg"></a>
  <a href="https://visitorbadge.io/status?path=https://github.com/oe-alliance-plugins/BMediaCenter"><img alt="Views" src="https://api.visitorbadge.io/api/visitors?path=https://github.com/oe-alliance-plugins/BMediaCenter&label=Views&countColor=blue&style=flat"></a>
  <a href="https://visitorbadge.io/status?path=https://github.com/oe-alliance-plugins/BMediaCenter"><img alt="Visitors today" src="https://api.visitorbadge.io/api/daily?path=https://github.com/oe-alliance-plugins/BMediaCenter&label=Visitors%20Today&countColor=blue&style=flat"></a>
</p>

---

### 📦 Overview

Turns the receiver into a media center: music, videos, pictures and web radio.

- **Music:** folders and playlists (m3u, pls, e2pls), shuffle and repeat, search, covers from the file, the folder or the Internet, lyrics that follow the music, screensaver
- **Videos:** covers and descriptions from TMDB, view with covers, continue watching, play a folder one after another, DVD
- **Pictures:** thumbnails, slide show with music, Exif data, turn pictures without changing the files
- **Web radio:** stations of [radio-browser.info](https://www.radio-browser.info) by country, genre or name, own favourites
- **Media servers:** music, videos and pictures of the UPnP/DLNA servers in the network, with search and covers, no other program is needed
- **Settings:** PIN when opening, media servers, sort order; the info key shows the page about the plugin

The favourites of the web radio and the list for "continue watching" are kept in `/etc/enigma2/bmediacenter`, an update does not touch them.

Services on the Internet: radio-browser.info, [LRCLIB](https://lrclib.net), iTunes and Deezer (covers), [TMDB](https://www.themoviedb.org). Covers and lyrics can be switched off in the settings. This plugin uses the TMDB API but is not endorsed or certified by TMDB.

Package: `enigma2-plugin-extensions-bmediacenter`

---

<div align="center">
<table>
  <tr>
    <td><b>🏗️ Build</b></td>
    <td>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/buildbot.yml"><img alt="Build" src="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/buildbot.yml/badge.svg"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/compile.yml"><img alt="Compile" src="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/compile.yml/badge.svg"></a>
      <br>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/pylint.yml"><img alt="Lint" src="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/pylint.yml/badge.svg"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/ruff.yml"><img alt="Ruff" src="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/ruff.yml/badge.svg"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/autotag.yml"><img alt="Autotag" src="https://github.com/oe-alliance-plugins/BMediaCenter/actions/workflows/autotag.yml/badge.svg"></a>
    </td>
  </tr>
  <tr>
    <td><b>🔍 Code quality</b></td>
    <td>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Quality Gate" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=alert_status"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Reliability" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=reliability_rating"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Security" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=security_rating"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Maintainability" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=sqale_rating"></a>
      <br>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Bugs" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=bugs"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Vulnerabilities" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=vulnerabilities"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Code smells" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=code_smells"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Duplicated lines" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=duplicated_lines_density"></a>
      <a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="Lines of code" src="https://sonarcloud.io/api/project_badges/measure?project=oe-alliance-plugins_BMediaCenter&metric=ncloc"></a>
    </td>
  </tr>
  <tr>
    <td><b>📦 Releases</b></td>
    <td>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/tags"><img alt="Latest version" src="https://img.shields.io/github/v/tag/oe-alliance-plugins/BMediaCenter?label=Latest%20version&color=darkviolet"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/releases/latest"><img alt="Release date" src="https://img.shields.io/github/release-date/oe-alliance-plugins/BMediaCenter?label=From&color=darkviolet"></a>
    </td>
  </tr>
  <tr>
    <td><b>📈 Activity</b></td>
    <td>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/commits"><img alt="Last commit" src="https://img.shields.io/github/last-commit/oe-alliance-plugins/BMediaCenter"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/commits"><img alt="Commits per year" src="https://img.shields.io/github/commit-activity/y/oe-alliance-plugins/BMediaCenter.svg?label=commits%2Fyear"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/commits"><img alt="Commits per month" src="https://img.shields.io/github/commit-activity/m/oe-alliance-plugins/BMediaCenter.svg?label=commits%2Fmonth"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/graphs/contributors"><img alt="Contributors" src="https://img.shields.io/github/contributors/oe-alliance-plugins/BMediaCenter?style=flat"></a>
    </td>
  </tr>
  <tr>
    <td><b>🤝 Community</b></td>
    <td>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/oe-alliance-plugins/BMediaCenter?style=flat"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/forks"><img alt="Forks" src="https://img.shields.io/github/forks/oe-alliance-plugins/BMediaCenter?style=flat"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/issues"><img alt="Issues" src="https://img.shields.io/github/issues/oe-alliance-plugins/BMediaCenter?color=blue&style=flat"></a>
      <a href="https://github.com/oe-alliance-plugins/BMediaCenter/pulls"><img alt="Pull requests welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat"></a>
    </td>
  </tr>
  <tr>
    <td><b>🧾 Project</b></td>
    <td>
      <a href="LICENSE.txt"><img alt="License GPLv3" src="https://img.shields.io/badge/License-GPLv3-blue.svg"></a>
      <img alt="Platform Enigma2" src="https://img.shields.io/badge/Platform-Enigma2-orange.svg">
      <a href="https://python.org"><img alt="Python 3" src="https://img.shields.io/badge/Python-3.x-darkviolet.svg?style=flat"></a>
    </td>
  </tr>
</table>
<a href="https://sonarcloud.io/summary/new_code?id=oe-alliance-plugins_BMediaCenter"><img alt="SonarQube Cloud" src="https://sonarcloud.io/images/project_badges/sonarcloud-light.svg"></a>
</div>

---

### 📜 License Information [![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

This is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation

This plugin is released under GPLv3. See [LICENSE](https://www.gnu.org/licenses/gpl-3.0.html#license-text) for full details.

<img width="120" height="58" alt="GPLv3_Logo svg" src="https://github.com/user-attachments/assets/67d32b0a-2a44-4fa9-a972-202daf28808e" />

---

### 🙏 Credits

**🧑‍💻 Author**
- Created by **Vu+**, maintained by the **OE-Alliance**

**Special thanks**
- **skullmonkey911** for the announcements of servers and the input of the IP address
- **catalinii** and **WXbet** for the options of `bmediacenter`
- The translators: openspateam, Manfred Aabye, Massimo Pissarello, Vytenis P., Rob van der Does, Kos, Ladislav Zilizi, esmos
- All contributors and testers
- Open source community
- Enigma2 developers

---

### 🤝 Contributing & Contact

BMediaCenter is created by users for users and we welcome every contribution. There are no highly paid developers. There are only users who have seen a problem and done their best to fix it. This means BMediaCenter will always need the contributions of users like you. How can you get involved?

For questions or feedback, feel free and please open an issue or contribute with a Pull Request!

Pull requests are very welcome for:
- **Coding:** Developers can help by fixing a bug, adding new features, Integration improvements, Feature enhancements
- **Localization:** Translate into your native language.
- **Helping users:** Our support process relies on enthusiastic contributors like you to help others.

Your contribution is very welcome! Follow these steps:

1. 🍴 Fork this repository
2. 🔄 Create a branch for your feature
3. 💻 Make your changes
4. ✅ Commit using conventional messages
5. 📤 Push to your branch
6. 🔍 Open a Pull Request

Enjoy and help us improve it today. :)

### 🚨 Disclaimer

The project author is not responsible for how this software is used by others. It is not intended to be used for accessing or distributing copyrighted materials without authorization.
Users are solely responsible for determining the legality of their actions.

This repository has no control over the streams, links, or the legality of the content provided by the different hosts (including all mirror sites). It is the end user's responsibility to ensure the legal use of these streams, and we strongly recommend verifying that the content complies with all applicable laws, including copyright laws and regulations of your country's jurisdiction before use.

---

### 🤝 Contributing Details

For detailed contributing guidelines including testing procedures and AI policy, please see [CONTRIBUTING.md](https://github.com/oe-alliance-plugins/.github/blob/main/docs/CONTRIBUTING.md).

---

⭐️ If you find this plugin useful, please give it a star on GitHub!
Thanks! ❤️ 💞 💖 ❤️‍🔥 💗
