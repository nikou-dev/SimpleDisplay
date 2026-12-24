"""python -m modules.tests.test_crowd [folder for pictures]

A host with ten PCs, and the ones it should keep out.
"""
from modules.tests.fakes import HOME, HOST_SCREENS, check, fake_picture, finish, shot, start_host, wait, wanted
from modules.core.client import Client
from modules.core.layout import Screen
from modules.core.options import Options
from modules.ui.settings import SettingsDialog
from modules.ui.theme import set_theme

set_theme("Dark")
options = Options(HOME / "host")
wanted[options["id"]] = HOST_SCREENS
options.save(role="host")
window = start_host(options)
window.resize(1120, 740)
host = window.session
code = options["code"]
crowd = []
names = ("LIVING-ROOM", "LAPTOP", "STUDIO", "KITCHEN", "OFFICE-2", "SERVER", "OLD-PC", "TEST-BENCH", "SPARE")
for i, name in enumerate(names):
    guest = Client(f"{i + 1:032x}")
    guest.name = name
    guest.screens = [Screen(guest.id, "D1", "1", 0, 0, *((1920, 1080), (2560, 1440), (1366, 768))[i % 3], True)]
    guest.join("127.0.0.1", host.port, code)
    crowd.append(guest)
check("ten PCs fit", wait(lambda: len(host.names) == 10 and all(guest.connected for guest in crowd), 20))
reasons = []
extra = Client("f" * 32)
extra.failed.connect(reasons.append)
extra.join("127.0.0.1", host.port, code)
check("the eleventh doesn't", wait(lambda: reasons == ["full"]))
for guest in crowd:
    guest.share_picture("D1", fake_picture(guest.screens[0]))
wait(lambda: len(window.board.map.pictures) == 11)
shot("ten-dark", window)
set_theme("Light")
window.apply_theme()
shot("ten-light", window)

byes = []
crowd[0].failed.connect(byes.append)
host.host.disconnect_pc(crowd[0].id)
check("disconnecting tells that PC", wait(lambda: byes == ["bye"]) and len(host.names) == 9)
reasons.clear()
stranger = Client("e" * 32)
stranger.failed.connect(reasons.append)
stranger.join("127.0.0.1", host.port, known={"digest": "0" * 64, "key": "0" * 128})
check("another host than before is not trusted", wait(lambda: reasons == ["stranger"]))

window.resize(800, 640)
shot("small-light", window)
dialog = SettingsDialog(options, window)
dialog.show_quietly()
shot("settings-light", dialog)
dialog.close()
window.stop_button.click()
check("back to the first page", window.pages.currentWidget() is window.start_page and options["role"] == "")
shot("start-light", window)
for guest in crowd:
    guest.stop()
window.close()
finish()
