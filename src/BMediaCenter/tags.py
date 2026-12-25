# Reads what enigma2 does not hand out: lyrics and playlists. Changes the orientation of JPEG files. No part of enigma2 is needed.
from os.path import basename, dirname, isfile, join, splitext
from re import compile as recompile
from struct import error as StructError, unpack
from urllib.parse import unquote

MAX_TAG = 16 * 1024 * 1024
LRC_TIME = recompile(r"\[(\d{1,3}):(\d{1,2})(?:[\.:](\d{1,3}))?\]")
LRC_WORD = recompile(r"<\d{1,3}:\d{1,2}(?:[\.:]\d{1,3})?>")


def readText(path):
	with open(path, "rb") as f:
		data = f.read(1024 * 1024)
	return decodeText(data)


def decodeText(data):
	if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
		return data.decode("utf-16", "replace")
	try:
		return data.decode("utf-8-sig")
	except UnicodeDecodeError:
		return data.decode("cp1252", "replace")


# Lyrics

def parseLrc(text):
	"""Sorted list of (seconds, line). Empty if the text has no times."""
	lines, offset = [], 0.0
	for line in text.splitlines():
		line = line.strip()
		if line.lower().startswith("[offset:"):
			try:
				offset = int(line[8:].rstrip("] ")) / 1000
			except ValueError:
				pass
			continue
		times = []
		match = LRC_TIME.match(line)
		while match:
			minutes, seconds, fraction = match.groups()
			times.append(int(minutes) * 60 + int(seconds) + (int(fraction) / 10 ** len(fraction) if fraction else 0))
			line = line[match.end():].lstrip()
			match = LRC_TIME.match(line)
		lines += [(max(0.0, time - offset), LRC_WORD.sub("", line).strip()) for time in times]
	return sorted(lines, key=lambda x: x[0])


def splitLyrics(text):
	"""(text without times, text with times or "")"""
	timed = parseLrc(text)
	if timed:
		return "\n".join(line for _time, line in timed), text
	return text.replace("\r\n", "\n").replace("\r", "\n").strip(), ""


def sidecarLyrics(path):
	base = splitext(path)[0]
	for extension in (".lrc", ".LRC", ".txt", ".TXT"):
		if isfile(base + extension):
			try:
				text = readText(base + extension)
			except OSError:
				continue
			if text.strip():
				return text
	return ""


def tagLyrics(path):
	try:
		with open(path, "rb") as f:
			head = f.read(12)
			f.seek(0)
			if head[:3] == b"ID3":
				return id3Lyrics(f)
			if head[:4] == b"fLaC":
				return flacLyrics(f)
			if head[4:8] == b"ftyp":
				return mp4Lyrics(f)
	except (OSError, ValueError, IndexError, StructError) as err:  # Also damaged files
		print(f"[BMediaCenter] Error: no lyrics read from '{path}': {err}")
	return ""


def localLyrics(path):
	"""Lyrics from a file next to the title or from its tags: (text, text with times)."""
	return splitLyrics(sidecarLyrics(path) or tagLyrics(path))


def syncsafe(data):
	return data[0] << 21 | data[1] << 14 | data[2] << 7 | data[3]


def id3Frame(data, pos, version):
	"""(name, length, flags) of a frame"""
	if version == 2:
		return data[pos:pos + 3], int.from_bytes(data[pos + 3:pos + 6], "big"), 0
	size = data[pos + 4:pos + 8]
	return data[pos:pos + 4], syncsafe(size) if version == 4 else int.from_bytes(size, "big"), data[pos + 9]


def id3Lyrics(f):
	head = f.read(10)
	version, flags, size = head[3], head[5], syncsafe(head[6:10])
	data = f.read(min(size, MAX_TAG))
	if flags & 0x80 and version < 4:
		data = data.replace(b"\xff\x00", b"\xff")
	pos = 0
	if flags & 0x40 and version > 2:  # Extended header
		pos = syncsafe(data[:4]) if version == 4 else unpack(">I", data[:4])[0] + 4
	header, wanted = (6, b"ULT") if version == 2 else (10, b"USLT")
	while pos + header <= len(data) and data[pos]:
		name, length, frameFlags = id3Frame(data, pos, version)
		if name == wanted and length > 4:
			return usltFrame(data[pos + header:pos + header + length], frameFlags, version)
		pos += header + length
	return ""


def usltFrame(frame, flags, version):
	if flags & (0x0C if version == 4 else 0xC0):  # Compressed or encrypted
		return ""
	if version == 4 and flags & 0x01:  # Data length indicator
		frame = frame[4:]
	if version == 4 and flags & 0x02:
		frame = frame.replace(b"\xff\x00", b"\xff")
	return usltText(frame)


def usltText(frame):
	encoding, body = frame[0], frame[4:]  # Byte 1 to 3: language, then a description up to a zero character.
	if encoding in (1, 2):
		end = 0
		while end + 1 < len(body) and body[end:end + 2] != b"\x00\x00":
			end += 2
		start, body = body[:2], body[end + 2:]
		if encoding == 2:
			return body.decode("utf-16-be", "replace").strip("\x00")
		if body[:2] not in (b"\xff\xfe", b"\xfe\xff"):
			body = (start if start in (b"\xff\xfe", b"\xfe\xff") else b"\xff\xfe") + body
		return body.decode("utf-16", "replace").strip("\x00")
	body = body.split(b"\x00", 1)[-1]
	return (body.decode("utf-8", "replace") if encoding == 3 else decodeText(body)).strip("\x00")


def flacLyrics(f):
	f.read(4)
	while True:
		head = f.read(4)
		if len(head) < 4:
			return ""
		size = int.from_bytes(head[1:], "big")
		if head[0] & 0x7F == 4:
			return vorbisLyrics(f.read(size))
		if head[0] & 0x80:
			return ""
		f.seek(size, 1)


def vorbisLyrics(data):
	pos = 4 + unpack("<I", data[:4])[0]
	count = unpack("<I", data[pos:pos + 4])[0]
	pos += 4
	for _index in range(count):
		size = unpack("<I", data[pos:pos + 4])[0]
		name, _separator, value = data[pos + 4:pos + 4 + size].partition(b"=")
		if name.upper() in (b"LYRICS", b"UNSYNCEDLYRICS", b"SYNCEDLYRICS"):
			return value.decode("utf-8", "replace")
		pos += 4 + size
	return ""


def mp4Lyrics(f):
	f.seek(0, 2)
	return mp4Atom(f, 0, f.tell(), [b"moov", b"udta", b"meta", b"ilst", b"\xa9lyr", b"data"])


def mp4Atom(f, start, end, names):
	while start + 8 <= end:
		f.seek(start)
		size, name = unpack(">I4s", f.read(8))
		header = 8
		if size == 1:
			size, header = unpack(">Q", f.read(8))[0], 16
		elif size == 0:
			size = end - start
		if size < header:
			return ""
		if name == names[0]:
			if len(names) == 1:
				f.seek(start + header + 8)  # Type and language
				return f.read(min(size - header - 8, MAX_TAG)).decode("utf-8", "replace")
			return mp4Atom(f, start + header + (4 if name == b"meta" else 0), start + size, names[1:])
		start += size
	return ""


# Playlists

def plsEntries(lines):
	values = {}
	for line in lines:
		key, separator, value = line.partition("=")
		if separator:
			values[key.strip().lower()] = value.strip()
	numbers = sorted(int(key[4:]) for key in values if key.startswith("file") and key[4:].isdecimal())
	return [(values.get(f"file{number}", ""), values.get(f"title{number}", "")) for number in numbers]


def m3uEntries(lines):
	entries, name = [], ""
	for line in lines:
		if line.upper().startswith("#EXTINF:"):
			name = line.partition(",")[2].strip()
		elif line and not line.startswith("#"):
			entries.append((line, name))
			name = ""
	return entries


def playlistTarget(directory, target):
	"""Address or absolute path"""
	if target.lower().startswith("file://"):
		return unquote(target[7:])
	if "://" in target:
		return target
	if not isfile(join(directory, target)):  # Written by Windows
		target = target.replace("\\", "/")
	return join(directory, target)


def parsePlaylist(path):
	"""List of (address or path, name) of a m3u, m3u8 or pls file; also of files with empty lines or from Windows."""
	try:
		lines = [line.strip() for line in readText(path).splitlines()]
	except OSError as err:
		print(f"[BMediaCenter] Error: playlist '{path}' not read: {err}")
		return []
	entries = plsEntries(lines[1:]) if lines and lines[0].lower() == "[playlist]" else m3uEntries(lines)
	found = [(playlistTarget(dirname(path), target), name) for target, name in entries if target]
	return [(target, name or unquote(basename(target.rstrip("/"))) or target) for target, name in found]


# JPEG

def jpegSegments(data):
	"""Yields (marker, start, end) of the segments before the picture data."""
	pos = 2
	while pos + 4 <= len(data) and data[pos] == 0xFF:
		marker = data[pos + 1]
		if marker == 0xFF:
			pos += 1
			continue
		if marker in (0xDA, 0xD9):
			return
		end = pos + 2 + int.from_bytes(data[pos + 2:pos + 4], "big")
		yield marker, pos, end
		pos = end


def orientation(data):
	"""1 to 8 as in the Exif data, 1 without any."""
	for marker, start, end in jpegSegments(data):
		segment = data[start + 4:end]
		if marker != 0xE1 or segment[:6] != b"Exif\x00\x00":
			continue
		tiff = segment[6:]
		order = {b"II": "little", b"MM": "big"}.get(tiff[:2])
		if not order:
			return 1
		pos = int.from_bytes(tiff[4:8], order)
		for index in range(int.from_bytes(tiff[pos:pos + 2], order)):
			entry = tiff[pos + 2 + index * 12:pos + 14 + index * 12]
			if int.from_bytes(entry[:2], order) == 0x0112:
				value = int.from_bytes(entry[8:10], order)
				return value if 1 <= value <= 8 else 1
		return 1
	return 1


TURN_RIGHT = {1: 6, 6: 3, 3: 8, 8: 1, 2: 7, 7: 4, 4: 5, 5: 2}


def rotatedCopy(source, target, turns, useExif=True):
	"""Copies a JPEG file with a new orientation in its Exif data, the original is not touched. False for other files."""
	with open(source, "rb") as f:
		data = f.read(64 * 1024 * 1024)
	if data[:3] != b"\xff\xd8\xff":
		return False
	value = orientation(data) if useExif else 1
	for _turn in range(turns % 4):
		value = TURN_RIGHT[value]
	tiff = b"MM\x00\x2a\x00\x00\x00\x08" + b"\x00\x01" + b"\x01\x12\x00\x03\x00\x00\x00\x01" + bytes((0, value, 0, 0)) + b"\x00\x00\x00\x00"
	exif = b"Exif\x00\x00" + tiff
	parts, last = [b"\xff\xd8", b"\xff\xe1", (len(exif) + 2).to_bytes(2, "big"), exif], 2
	for marker, start, end in jpegSegments(data):
		parts.append(data[last:start] if marker == 0xE1 else data[last:end])
		last = end
	parts.append(data[last:])
	with open(target, "wb") as f:
		f.write(b"".join(parts))
	return True
