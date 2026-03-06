#!/usr/bin/env python

import io
import math
import shlex
import struct
from argparse import ArgumentDefaultsHelpFormatter, ArgumentParser, Namespace
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any


def parse_args() -> Namespace:
    parser = ArgumentParser(
        description="""A naive discography organizer. It recursively searches a
        directory for MP3 files and copies them in such tree that is easy to navigate
        through on very simple media players (like car media without rich
        navigation).""",
        formatter_class=ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "src_dir",
        type=Path,
        help="path to the directory to recursively search for .mp3 files",
    )
    parser.add_argument(
        "dest_dir", type=Path, help="path to the directory to build the discography"
    )
    parser.add_argument(
        "--forbidden-chars",
        # https://en.wikipedia.org/wiki/Design_of_the_FAT_file_system#Directory_table
        default=r'"*/:<>?\|',
        help="sequence of chars to remove from the output name fields. Could be "
        "useful if the destination filesystem does not support these chars",
    )
    parser.add_argument(
        "--separator",
        default=" - ",
        help="string to place between the output name fields",
    )
    return parser.parse_args()


EXTENDED_HEADER_MASK = 1 << 6


class FrameId(Enum):
    ARTIST = b"TPE1"
    YEAR = b"TYER"
    ALBUM = b"TALB"
    NUMBER = b"TRCK"
    TRACK = b"TIT2"


ENCODINGS = {0: "iso-8859-1", 1: "utf-16"}


def normalize_text(text: str, forbidden_chars: str) -> str:
    for c in forbidden_chars:
        text = text.replace(c, "")
    return " ".join(text.split())


def read_text(file: io.Reader[bytes], size: int) -> str:
    (encoding_code,) = struct.unpack("B", file.read(1))
    size -= 1
    encoding = ENCODINGS[encoding_code]
    if encoding == "utf-16":
        bom = file.read(2)
        size -= 2
        match bom:
            case b"\xff\xfe":
                encoding = f"{encoding}-le"
            case b"\xfe\xff":
                encoding = f"{encoding}-be"
            case _:
                raise RuntimeError("bad Unicode BOM")
    return file.read(size).decode(encoding).split("\0")[0]


@dataclass(init=False)
class Track:
    src: Path
    artist: str
    year: int
    album: str
    number: int
    track: str

    def __init__(self, src: Path, forbidden_chars: str) -> None:
        self.src = src
        with open(src, "rb") as file:
            identifier = file.read(3)
            if identifier != b"ID3":
                raise RuntimeError("no ID3v2 signature")
            (version, _) = struct.unpack(">2B", file.read(2))
            if version != 3:
                raise RuntimeError(f"unsupported ID3v2 version {version}")
            (flags,) = struct.unpack("B", file.read(1))
            (size,) = struct.unpack(">I", file.read(4))
            size *= 4
            if flags & EXTENDED_HEADER_MASK != 0:
                raise NotImplementedError("extended header is not supported")
            frames_to_find = {fi.value for fi in FrameId}
            while size > 0:
                frame_id = file.read(4)
                if frame_id == b"\0" * 4:
                    break
                (frame_size,) = struct.unpack(">I", file.read(4))
                file.seek(2, io.SEEK_CUR)
                if frame_id in frames_to_find:
                    if frame_id in (
                        FrameId.ARTIST.value,
                        FrameId.ALBUM.value,
                        FrameId.TRACK.value,
                    ):
                        text = read_text(file, frame_size)
                        text = normalize_text(text, forbidden_chars)
                        if frame_id == FrameId.ARTIST.value:
                            self.artist = text
                        elif frame_id == FrameId.ALBUM.value:
                            self.album = text
                        else:
                            assert frame_id == FrameId.TRACK.value
                            self.track = text
                    elif frame_id == FrameId.YEAR.value:
                        # Year must be a number below 10000, so try to read the first
                        # four chars and parse an int from them
                        self.year = int(read_text(file, frame_size)[:4])
                    else:
                        assert frame_id == FrameId.NUMBER.value
                        text = read_text(file, frame_size)
                        self.number = int(text.split("/")[0])
                    frames_to_find.remove(frame_id)
                    if not frames_to_find:
                        return
                else:
                    file.seek(frame_size, io.SEEK_CUR)
                size -= 10 + frame_size
            raise RuntimeError("no enough tags")

    def folder(self, separator: str) -> str:
        fields = (self.artist, str(self.year), self.album)
        return separator.join(fields)

    def filename(self, digits: int, separator: str) -> str:
        fields = (f"{self.number:0{digits}}", f"{self.track}.mp3")
        return separator.join(fields)


ESC = "\x1b"
CSI = f"{ESC}["
RED_CODE = 31
RESET_CODE = 0


def set_color(code: int) -> None:
    print(f"{CSI}{code}m", end="")


def eprint(*args: Any, **kwargs: Any) -> None:
    set_color(RED_CODE)
    print(*args, **kwargs)
    set_color(RESET_CODE)


def quote_path(path: Path) -> str:
    return shlex.quote(str(path))


def collect_tracks(src_dir: Path, forbidden_chars: str) -> list[Track]:
    tracks = []
    for src in src_dir.rglob("*.mp3"):
        print("Parsing", quote_path(src), end="...\n")
        try:
            track = Track(src, forbidden_chars)
        except Exception as e:
            eprint(" ", e)
            continue
        tracks.append(track)
    return tracks


def organize_tracks(tracks: list[Track], dest_dir: Path, separator: str) -> None:
    max_numbers: dict[str, int] = {}
    folders: list[str] = []
    for track in tracks:
        folder = track.folder(separator)
        folders.append(folder)
        number = track.number
        max_number = max_numbers.get(folder)
        max_numbers[folder] = number if max_number is None else max(max_number, number)
    for track, folder in zip(tracks, folders):
        max_number = max_numbers[folder]
        digits = math.ceil(math.log10(max_number + 1))
        filename = track.filename(digits, separator)
        dest = dest_dir / folder / filename
        print("Copying...")
        print(" ", "<", quote_path(track.src))
        print(" ", ">", quote_path(dest))
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as output_file, open(track.src, "rb") as input_file:
            output_file.write(input_file.read())


def main() -> None:
    args = parse_args()
    tracks = collect_tracks(args.src_dir, args.forbidden_chars)
    organize_tracks(tracks, args.dest_dir, args.separator)


if __name__ == "__main__":
    main()
