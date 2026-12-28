# The media servers of the network for the lists and the pictures. Everything that waits for a server runs in a thread.
from os import remove
from os.path import isfile
from time import monotonic

from twisted.internet import reactor
from twisted.internet.threads import deferToThread

from .upnp import FOLDER, SERVERS, Entry, UpnpError, discovery


class Network:
	"""Remembers the servers, folders and files that were shown. The path of a file is its address."""

	SEARCH_AGAIN = 10  # seconds

	def __init__(self):
		self.number = 0
		self.clear()
		reactor.addSystemEventTrigger("before", "shutdown", self.clear)  # enigma2 waits for the threads when it ends.

	def clear(self):
		self.servers = {}  # path: server
		self.folders = {}  # path: (server, id, title, cover)
		self.files = {}  # path: entry
		self.searching = False
		self.searchTime = 0
		self.changed = None
		self.number += 1  # Whatever is still running belongs to the last visit.

	# Servers

	def search(self, changed):
		"""Calls changed() for each new server and at the end."""
		self.changed = changed
		if self.searching or (self.servers and monotonic() - self.searchTime < self.SEARCH_AGAIN):
			return
		self.searching = True
		number = self.number
		job = deferToThread(discovery.run, lambda server: reactor.callFromThread(self.found, number, server))
		job.addCallbacks(lambda _count: self.searched(number), lambda failure: self.searched(number, failure))

	def found(self, number, server):
		if number == self.number:
			path = f"{SERVERS}{server.udn}/0"
			self.servers[path] = server
			self.folders[path] = (server, "0", server.name, "")
			self.changed()

	def searched(self, number, failure=None):
		if failure:
			print(f"[BMediaCenter] Error: search for media servers failed: {failure.getErrorMessage()}")
		if number == self.number:
			self.searching = False
			self.searchTime = monotonic()
			self.changed()

	# Folders and files, for a thread

	def load(self, path):
		"""The entries of a folder, None if the server does not answer."""
		server, folderId = self.folders[path][:2]
		try:
			entries = server.folder(folderId)
		except UpnpError as error:
			print(f"[BMediaCenter] Error: {server.name}: {error}")
			return None
		for entry in entries:
			if entry.kind == FOLDER:
				entry.url = f"{SERVERS}{server.udn}/{entry.entryId}"
				self.folders[entry.url] = (server, entry.entryId, entry.title, entry.cover)
			elif entry.url:
				self.files[entry.url] = entry
		return [x for x in entries if x.url]

	def find(self, path, kinds, text, maxEntries):
		"""The addresses of all files below the folder whose title contains all the words."""
		if path not in self.folders:
			return []
		server, folderId = self.folders[path][:2]
		number = self.number
		try:
			entries = server.find(folderId, kinds, text.split(), maxEntries, lambda: number != self.number)
		except UpnpError as error:
			print(f"[BMediaCenter] Error: {server.name}: {error}")
			return []
		self.files.update({x.url: x for x in entries})
		return list(dict.fromkeys([x.url for x in entries]))

	# What is known about a path

	def folderName(self, path):
		return self.folders[path][2] if path in self.folders else ""

	def title(self, path):
		return self.files[path].title if path in self.files else ""

	def kind(self, path):
		return self.files[path].kind if path in self.files else ""

	def cover(self, path):
		if path in self.files:
			return self.files[path].cover
		return self.folders[path][3] if path in self.folders else ""

	def tags(self, path):
		entry = self.files.get(path)
		values = {"artist": entry.artist, "album": entry.album, "year": entry.date[:4], "genre": entry.genre} if entry else {}
		return {key: value for key, value in values.items() if value}

	def addFile(self, path, title, kind):
		"""A file of an earlier visit"""
		if path not in self.files:
			self.files[path] = Entry(kind, path, title)
			self.files[path].url = path


class Downloads:
	"""Pictures of the servers as files in the memory of the receiver: enigma2 only shows files."""

	MAX_FILES, MAX_BYTES, KEEP = 60, 32 * 1024 * 1024, 3
	MAX_PICTURE = 24 * 1024 * 1024
	PARALLEL = 3

	def __init__(self, directory):
		self.directory = directory
		self.number = 0
		self.running = 0
		self.clear()

	def clear(self):
		self.files = {}  # address: (path, size), the oldest first
		self.failed = set()
		self.waiting = []
		self.callbacks = {}

	def local(self, url):
		"""None: not loaded"""
		if url not in self.files:
			return None
		self.files[url] = self.files.pop(url)  # Now it is the last one that is deleted.
		path = self.files[url][0]
		return path if isfile(path) else None

	def load(self, url, callback=None):
		"""Calls callback(url, path), at once if the picture is there. The path is None if it cannot be loaded."""
		path = self.local(url)
		if path or url in self.failed:
			if callback:
				callback(url, path)
			return
		if url not in self.callbacks:
			self.callbacks[url] = []
			self.waiting.append(url)
		if callback and callback not in self.callbacks[url]:
			self.callbacks[url].append(callback)
		self.startNext()

	def startNext(self):
		while self.waiting and self.running < self.PARALLEL:
			self.start(self.waiting.pop())  # The last one is on the screen now.

	def start(self, url):
		self.running += 1
		self.number += 1
		job = deferToThread(self.fetch, url, f"server{self.number}")
		job.addCallbacks(lambda result: self.finished(url, *result), lambda _failure: self.finished(url))

	def fetch(self, url, name):
		from .net import loadPicture  # Loads requests, that takes time and is only needed with a server.
		path = loadPicture(url, self.directory, name, self.MAX_PICTURE)
		size = 0
		if path:
			with open(path, "rb") as f:
				size = f.seek(0, 2)
		return path, size

	def finished(self, url, path=None, size=0):
		self.running -= 1
		callbacks = self.callbacks.pop(url, None)
		if callbacks is None:  # The media center was closed.
			self.delete(path)
		else:
			if path:
				self.files[url] = (path, size)
				self.makeRoom()
			else:
				self.failed.add(url)
			for callback in callbacks:
				callback(url, path)
		self.startNext()

	def makeRoom(self):
		while len(self.files) > self.KEEP and (len(self.files) > self.MAX_FILES or sum([x[1] for x in self.files.values()]) > self.MAX_BYTES):
			self.delete(self.files.pop(next(iter(self.files)))[0])

	def delete(self, path):
		if path:
			try:
				remove(path)
			except OSError:
				pass


network = Network()
