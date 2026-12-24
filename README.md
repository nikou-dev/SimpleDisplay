<img src="modules/assets/icon.svg" width="96" alt="">

# SimpleDisplay

One mouse and keyboard for up to 10 Windows PCs (10 or 11). Move the pointer over the edge of a screen, and it goes
on to the next PC.

![Hosting, joining, arranging the screens and moving between the PCs](docs/showcase.gif)

## Install it

Run `SimpleDisplay-Setup.exe` on every PC. It needs no Python, and it lets SimpleDisplay through Windows Firewall.

To build that file, double-click `build.bat`. It needs Python 3.11 or newer and
[NSIS 3](https://nsis.sourceforge.io/Download), and creates `dist\SimpleDisplay-Setup.exe`.

To start it without installing, in PowerShell in this folder:

    python -m pip install -r requirements.txt
    python simpledisplay.py

Let Python through Windows Firewall when it asks. Otherwise the other PCs can't reach the host.

## Use it

1. On the PC with the mouse and keyboard you want to use, choose **Host**.
2. On the others, choose **Join**, pick the host and type its 6-digit code. After that they connect by themselves
   when SimpleDisplay is open.
3. On the host, drag the screens to where they are on your desk.

| On the host | What happens |
| ----------- | ------------ |
| Drag a screen | It goes where you put it |
| Drag with Ctrl | It snaps when an edge is really close to the edge of another screen |
| Drag over empty space, or Ctrl+click screens | Selects several. Drag one of them to move them all |
| Esc while dragging | It goes back |
| The slider below a PC | How fast the pointer is there, from 0.2 to 3 times. Double-click for normal |
| Line up screens | All PCs next to each other again |
| Pause | The PCs stay connected, but the pointer stays on the host |

- The pointer also crosses a gap: it goes to the next screen that is level with it.
- The keyboard types on the PC where the pointer is.
- A client hides its pointer while the pointer is on another PC. Its own mouse brings it back until that is still for
  3 seconds.
- While a mouse button is down, the pointer stays on its PC.
- Text you copy on one PC can be pasted on the others. What password managers mark as secret stays where it is.
- The small pictures of the screens are only made while a window of SimpleDisplay shows them. Every connected PC can
  see them. Each PC can turn its own off in the settings.

## Good to know

- Everything between the PCs is encrypted, but a PC with the code can see the pictures and what you copy. Only
  give the code to your own PCs.
- Windows doesn't let normal programs control windows that run as administrator, its administrator prompts or the
  lock screen. If one of them shows up on the host, the pointer comes back to it. So Ctrl+Alt+Del always brings it back.
- Games that keep the pointer in their window keep it. Games that read the mouse directly may not turn right on a client.
- Windows hides the pointer of a PC without a mouse. SimpleDisplay then turns on Mouse Keys there while it is connected.
- Settings are saved in `%LOCALAPPDATA%\SimpleDisplay`. `identity.pem` in there is the key of this PC: keep it to yourself.
- What the PCs say to each other is in `PROTOCOL.md`.

## Tests

- `python -m modules.tests.test_layout`, `test_app` and `test_crowd` (the same way) don't touch your mouse or keyboard.
- `python -m modules.tests.try_pointer` tries the real hooks. It moves the pointer for about two seconds.
- `python -m modules.tests.showcase` makes the picture at the top again. It needs [ffmpeg](https://ffmpeg.org).
