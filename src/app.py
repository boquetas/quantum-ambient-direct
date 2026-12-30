"""Windows tray application. No network, microphone access or persistent logs."""

import subprocess
import sys
import threading
import time
import winreg
from pathlib import Path
from queue import Empty, Queue

import comtypes
import win32api as api
import win32con as wc
import win32event
import win32gui as gui
from pycaw.pycaw import AudioUtilities

import device
from mixer import MEDIA, PROFILES, ROOM, Mix, Playback

TITLE = "Quantum Ambient Direct"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
CALLBACK = wc.WM_APP + 1
UPDATE = wc.WM_APP + 2
FROZEN = getattr(sys, "frozen", False)


def playback_outputs():
    outputs = [
        x
        for x in AudioUtilities.GetAllDevices()
        if x.state.value == 1
        and x.id.startswith("{0.0.0.")
        and "quantum910 wireless" in str(x.FriendlyName).lower()
    ]
    result = {}
    for label in ("game", "chat"):
        matches = [x for x in outputs if label in x.FriendlyName.lower()]
        if len(matches) != 1:
            return {}
        result[label] = matches[0].EndpointVolume
    return result


def quiet():
    outputs = playback_outputs()
    return len(outputs) == 2 and all(
        v.GetMute() or v.GetMasterVolumeLevelScalar() <= 0.2001
        for v in outputs.values()
    )


def diagnose():
    device.check_sdk()
    with device.control() as (d, _):
        if device.read(d, 0x68)[1] != 1:
            raise RuntimeError("Headset disconnected")
        if device.read(d, 0x51) != device.FIRMWARE:
            raise RuntimeError("Unverified firmware")
        return "Dongle, firmware and SDK match. " + (
            "Volume check passed."
            if quiet()
            else "Mute or lower Game and Chat to 20%. Check endpoint names if both are already low."
        )


def startup(enable=None):
    command = subprocess.list2cmdline([sys.executable, "--watch"])
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        RUN_KEY,
        0,
        winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
    ) as key:
        if enable is True:
            winreg.SetValueEx(key, TITLE, 0, winreg.REG_SZ, command)
        if enable is False:
            try:
                winreg.DeleteValue(key, TITLE)
            except FileNotFoundError:
                pass
        try:
            return winreg.QueryValueEx(key, TITLE)[0] == command
        except FileNotFoundError:
            return False


def message(text):
    gui.MessageBox(0, text, TITLE, wc.MB_OK | wc.MB_ICONINFORMATION)


class Tray:
    def __init__(self, watch):
        self.status = "Waiting for dongle"
        self.auto = threading.Event()
        if watch:
            self.auto.set()
        self.stop = threading.Event()
        self.commands = Queue(maxsize=1)
        self.busy = False
        self.mix = Mix.load()
        self.playback = Playback()
        instance = api.GetModuleHandle(None)
        cls = gui.WNDCLASS()
        cls.hInstance = instance
        cls.lpszClassName = "QuantumAmbientDirectTray"
        cls.lpfnWndProc = {
            CALLBACK: self.menu,
            UPDATE: self.update,
            wc.WM_DESTROY: self.destroy,
            gui.RegisterWindowMessage("TaskbarCreated"): self.add,
        }
        atom = gui.RegisterClass(cls)
        self.hwnd = gui.CreateWindow(atom, TITLE, 0, 0, 0, 0, 0, 0, 0, instance, None)
        self.icon = gui.LoadImage(
            0,
            str(Path(__file__).with_name("headset.ico")),
            wc.IMAGE_ICON,
            0,
            0,
            wc.LR_LOADFROMFILE | wc.LR_DEFAULTSIZE,
        )
        self.add()

    def data(self):
        return (
            self.hwnd,
            1,
            gui.NIF_ICON | gui.NIF_TIP | gui.NIF_MESSAGE,
            CALLBACK,
            self.icon,
            (TITLE + " - " + self.status)[:63],
        )

    def add(self, *args):
        gui.Shell_NotifyIcon(gui.NIM_ADD, self.data())
        return 0

    def update(self, *args):
        gui.Shell_NotifyIcon(gui.NIM_MODIFY, self.data())
        return 0

    def report(self, text):
        if self.stop.is_set() or self.status == text:
            return
        self.status = text
        gui.PostMessage(self.hwnd, UPDATE, 0, 0)

    def menu(self, hwnd, msg, w, l):
        if l not in (wc.WM_RBUTTONUP, wc.WM_LBUTTONUP):
            return 0
        menu = gui.CreatePopupMenu()

        def add(i, label, flags=0):
            gui.AppendMenu(menu, wc.MF_STRING | flags, i, label)

        try:
            add(0, self.status, wc.MF_GRAYED)
            lock = wc.MF_GRAYED if self.busy or not self.commands.empty() else 0
            add(1, "Activate ambient", lock)
            add(2, "Turn off ambient", lock)
            gui.AppendMenu(menu, wc.MF_SEPARATOR, 0, "")
            add(0, "Listening profile", wc.MF_GRAYED)
            options = {}
            current = self.mix
            for action, (title, preset) in enumerate(PROFILES.items(), start=10):
                options[action] = preset
                add(action, title, lock | (wc.MF_CHECKED if current == preset else 0))
            advanced = gui.CreatePopupMenu()
            custom = current not in PROFILES.values()
            saved = Mix.load("CustomMix")
            if not custom and saved not in PROFILES.values():
                options[20] = saved
                gui.AppendMenu(advanced, wc.MF_STRING, 20, "Restore custom mix")
            gui.AppendMenu(
                menu,
                wc.MF_POPUP | lock | (wc.MF_CHECKED if custom else 0),
                advanced,
                "Advanced mix" + (" (custom)" if custom else ""),
            )
            for field, title, values in [
                ("game", "Game audio", MEDIA),
                ("chat", "Chat audio", MEDIA),
                ("ambient", "Ambient gain", ROOM),
            ]:
                sub = gui.CreatePopupMenu()
                value = getattr(current, field)
                for offset in values:
                    action = 100 + len(options)
                    options[action] = current.updated(field, offset)
                    flag = wc.MF_CHECKED if offset == value else 0
                    label = f"{offset} dB"
                    if offset == 0 and field != "ambient":
                        label += " (no reduction)"
                    if offset == -1 and field == "ambient":
                        label += " (default)"
                    gui.AppendMenu(sub, wc.MF_STRING | flag, action, label)
                gui.AppendMenu(advanced, wc.MF_POPUP, sub, f"{title}    {value} dB")
            gui.AppendMenu(advanced, wc.MF_STRING, 8, "Reset mix to defaults")
            gui.AppendMenu(menu, wc.MF_SEPARATOR, 0, "")
            add(3, "Watch TalkThru button", wc.MF_CHECKED if self.auto.is_set() else 0)
            if FROZEN:
                add(
                    4,
                    "Start with Windows and watch button",
                    wc.MF_CHECKED if startup() else 0,
                )
            add(5, "Read-only check", lock)
            add(6, "How to use")
            add(7, "Exit", lock)
            x, y = gui.GetCursorPos()
            try:
                gui.SetForegroundWindow(hwnd)
            except gui.error:
                # Windows can refuse focus when another window is foreground.
                pass
            choice = gui.TrackPopupMenu(
                menu, wc.TPM_RETURNCMD | wc.TPM_RIGHTBUTTON, x, y, 0, hwnd, None
            )
            gui.PostMessage(hwnd, wc.WM_NULL, 0, 0)
            if choice == 8 or choice in options:
                mix = Mix() if choice == 8 else options[choice]
                try:
                    if custom and mix in PROFILES.values():
                        current.save("CustomMix")
                    mix.save()
                    self.commands.put_nowait(mix)
                except OSError:
                    message("Cannot save the mix for this Windows user.")
            if choice in (1, 2, 5):
                self.commands.put_nowait(choice)
            if choice == 3:
                if self.auto.is_set():
                    self.auto.clear()
                else:
                    self.auto.set()
            if choice == 4 and FROZEN:
                if startup(not startup()):
                    self.auto.set()
            if choice == 6:
                message(HELP)
            if choice == 7:
                gui.DestroyWindow(hwnd)
        finally:
            gui.DestroyMenu(menu)
        return 0

    def destroy(self, *args):
        self.stop.set()
        gui.Shell_NotifyIcon(gui.NIM_DELETE, (self.hwnd, 1))
        gui.PostQuitMessage(0)
        return 0

    def select_mix(self, d, x, mix):
        previous = self.mix
        self.mix = mix
        if not self.playback.levels:
            self.report("Mix saved for next activation")
            return
        if device.read(d, 0x45)[1] != 2 or device.read(d, 0x68)[1] != 1:
            self.playback.finish()
            return
        self.playback.update(mix)
        if previous.ambient != mix.ambient:
            device.activate(
                d,
                x,
                2,
                quiet,
                lambda: not self.stop.is_set(),
                self.report,
                gain=mix.ambient,
                retune=True,
            )
        elif any(not level.owned for level in self.playback.levels.values()):
            self.report("Manual volume kept; mix saved")
        else:
            self.report("Active mix updated")

    def watch(self, d, x):
        self.mix = Mix.load()
        try:
            self.listen(d, x)
        finally:
            self.playback.finish()

    def listen(self, d, x):
        last = device.read(d, 0x45)[1]
        self.report("Connected")
        next_poll = 0
        while not self.stop.is_set():
            if self.playback.levels and time.monotonic() >= next_poll:
                next_poll = time.monotonic() + 1
                last_mode = device.read(d, 0x45)[1]
                if last_mode != 2 or device.read(d, 0x68)[1] != 1:
                    self.playback.finish()
                    self.report("Ambient ended")
                else:
                    self.playback.update(self.mix)
            try:
                command = self.commands.get_nowait()
            except Empty:
                command = None
            if command is None:
                event = bytes(d.read(64, 400))
                if not event or event[0] != 2:
                    continue
                time.sleep(0.13)
                current = device.read(d, 0x45)[1]
                press = device.new_press(last, event, current)
                last = current
                if current in (0, 1):
                    self.playback.finish()
                    self.report("ANC" if current else "Off")
                if not press or not self.auto.is_set():
                    continue
            self.busy = True
            try:
                if isinstance(command, Mix):
                    self.select_mix(d, x, command)
                elif command == 5:
                    message(diagnose())
                elif command == 2:
                    device.turn_off(d, x)
                    self.playback.finish()
                    self.report("Off")
                else:

                    def enabled():
                        return not self.stop.is_set() and (
                            command == 1 or self.auto.is_set()
                        )

                    device.activate(
                        d,
                        x,
                        0 if command == 1 else 2,
                        quiet,
                        enabled,
                        self.report,
                        gain=self.mix.ambient,
                        on_active=lambda: self.playback.start(
                            playback_outputs(), self.mix
                        ),
                    )
            except (RuntimeError, OSError) as exc:
                self.report(str(exc))
            finally:
                self.busy = False
                last = device.read(d, 0x45)[1]
                if last != 2:
                    self.playback.finish()

    def worker(self):
        comtypes.CoInitialize()
        try:
            while not self.stop.is_set():
                try:
                    with device.control() as (d, x):
                        self.watch(d, x)
                except Exception as exc:
                    self.report(
                        str(exc)
                        if isinstance(exc, RuntimeError)
                        else "Check dongle and audio devices"
                    )
                    try:
                        command = self.commands.get_nowait()
                    except Empty:
                        command = None
                    if isinstance(command, Mix):
                        self.mix = command
                    elif command == 5:
                        message(self.status)
                    self.stop.wait(2)
        finally:
            comtypes.CoUninitialize()

    def run(self):
        thread = threading.Thread(target=self.worker)
        if "--smoke" in sys.argv:
            self.stop.set()
        thread.start()
        try:
            gui.PumpMessages()
        finally:
            self.stop.set()
            thread.join()


HELP = """Disable sidetone and start with ANC and TalkThru off. The boom may stay down for calls.
Mute Game and Chat or lower both to 20% or less. Keep Bluetooth low.

Click the headset icon in the notification area to activate ambient mode or enable button monitoring. If activation is blocked, the physical button can leave stock TalkThru on. Never raise volume to compensate.

Choose a listening profile before activating or while listening. Pause media before switching profiles.
Music and surroundings keeps PC volume unchanged.
In-person conversation lowers both PC outputs to hear the room.
Voice chat keeps Chat clear by lowering Game and room sound.
Advanced mix lets you fine-tune each level. Phone volume stays under your control.

Pause before switching off or exiting. Temporary Windows reductions are restored unless you changed the level yourself. Exit leaves the headset mode unchanged."""


def main():
    if "--check" in sys.argv:
        try:
            result = diagnose()
        except Exception as e:
            if "--silent" not in sys.argv:
                message(str(e))
            return 2
        if "--silent" not in sys.argv:
            message(result)
        return 0
    mutex = win32event.CreateMutex(
        None,
        False,
        r"Local\JBL910AmbienteDireto_bandeja"
        + ("_smoke" if "--smoke" in sys.argv else ""),
    )
    if api.GetLastError() == 183:
        message("A button monitor is already running. Check the tray.")
        return 1
    try:
        if "--watch" not in sys.argv and "--smoke" not in sys.argv:
            message(HELP)
        tray = Tray("--watch" in sys.argv)
        if "--smoke" in sys.argv:
            gui.PostMessage(tray.hwnd, wc.WM_CLOSE, 0, 0)
        tray.run()
    finally:
        api.CloseHandle(mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
