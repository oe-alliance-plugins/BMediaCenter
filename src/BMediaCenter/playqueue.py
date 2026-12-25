# The order of the titles, without any part of enigma2.
from collections import namedtuple
from random import shuffle as mix

Entry = namedtuple("Entry", "path name logo uuid", defaults=("", ""))


class PlayQueue:
	def __init__(self):
		self.entries = []
		self.index = -1
		self.repeat = "off"
		self.shuffled = False
		self.order = []

	@property
	def current(self):
		return self.entries[self.index] if 0 <= self.index < len(self.entries) else None

	def set(self, entries, index=0):
		self.entries = list(entries)
		self.index = index if 0 <= index < len(self.entries) else (0 if self.entries else -1)
		self.newOrder()

	def add(self, entries):
		first = len(self.entries)
		self.entries += entries
		added = list(range(first, len(self.entries)))
		if self.shuffled:
			mix(added)
		self.order += added
		if self.index < 0 and self.entries:
			self.index = self.order[0]

	def remove(self, index):
		if not 0 <= index < len(self.entries):
			return
		del self.entries[index]
		self.order = [i - (i > index) for i in self.order if i != index]
		if index < self.index or self.index >= len(self.entries):
			self.index -= 1

	def setShuffle(self, shuffled):
		self.shuffled = shuffled
		self.newOrder()

	def newOrder(self):
		self.order = list(range(len(self.entries)))
		if self.shuffled and self.order:
			mix(self.order)
			if self.index in self.order:  # The current title stays the first one, so none is left out.
				self.order.remove(self.index)
				self.order.insert(0, self.index)

	def select(self, index):
		if 0 <= index < len(self.entries):
			self.index = index
			if self.shuffled:
				self.newOrder()
			return True
		return False

	def step(self, count):
		"""Moves by the keys: always goes on at the other end."""
		if not self.entries:
			return False
		self.index = self.order[(self.order.index(self.index) + count) % len(self.order)]
		return True

	def finished(self):
		"""Moves after the end of a title. False: nothing more to play."""
		if not self.entries:
			return False
		if self.repeat == "single":
			return True
		position = self.order.index(self.index) + 1
		if position < len(self.order):
			self.index = self.order[position]
			return True
		if self.repeat == "all":
			last = self.index
			if self.shuffled and len(self.entries) > 1:
				mix(self.order)
				if self.order[0] == last:  # Not the same title twice in a row.
					self.order.append(self.order.pop(0))
			self.index = self.order[0]
			return True
		return False
