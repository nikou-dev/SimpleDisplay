"""The saved options."""
import json
import os
import re
import secrets
import uuid
from pathlib import Path

FOLDER = Path(os.environ["LOCALAPPDATA"]) / "SimpleDisplay"
THEMES = ("System", "Light", "Dark")
DEFAULTS = {"theme": "System",
            "role": "",  # "host" or "client": what this PC was the last time
            "id": "",  # tells the PCs apart
            "code": "",  # what a PC has to know to join this one
            "clipboard": True, "pictures": True,  # what this PC shares
            "host": {},  # the one this PC joined: name, address, port, digest, key
            "speeds": {},  # of the pointer on each PC that joined, in tenths
            "places": {},  # where the screens of each PC are on the layout
            "window": ""}  # its size and place


def new_code():
    return f"{secrets.randbelow(1000000):06}"


def good_places(places):
    """Only what can be used, because a person can edit the file."""
    def good(place):
        return isinstance(place, list) and len(place) == 2 and all(
            type(value) is int and abs(value) < 10 ** 6 for value in place)
    return {pc: {screen: place for screen, place in screens.items() if good(place)}
            for pc, screens in places.items() if isinstance(screens, dict)}


SPEEDS = 2, 30  # tenths; 10 is as fast as on the host


class Options(dict):
    def __init__(self, folder=FOLDER):
        super().__init__(DEFAULTS)
        self.folder = Path(folder)
        self.file = self.folder / "settings.json"
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            self.update({name: saved[name] for name, default in DEFAULTS.items()
                         if type(saved.get(name)) is type(default)})
        self["speeds"] = {pc: max(SPEEDS[0], min(speed, SPEEDS[1])) for pc, speed in self["speeds"].items()
                          if type(speed) is int}
        self["places"] = good_places(self["places"])
        if self["theme"] not in THEMES:
            self["theme"] = "System"
        if self["role"] not in ("", "host", "client"):
            self["role"] = ""
        host = self["host"]
        if not (all(type(host.get(name)) is str for name in ("name", "address", "digest", "key"))
                and type(host.get("port")) is int and 0 < host["port"] < 65536
                and re.fullmatch(r"[0-9a-f]{128}", host["key"])):
            self["host"] = {}
        if not re.fullmatch(r"\d{6}", self["code"], re.ASCII) or not re.fullmatch(r"[0-9a-f]{32}", self["id"]):
            self.save(code=new_code(), id=uuid.uuid4().hex)

    def save(self, **changes):
        """Not being able to save is not worth a message: everything still works until the app closes."""
        self.update(changes)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            fresh = self.file.with_suffix(".new")  # so a crash can't leave half a file
            fresh.write_text(json.dumps(self, indent=2), encoding="utf-8")
            fresh.replace(self.file)
        except OSError:
            pass
