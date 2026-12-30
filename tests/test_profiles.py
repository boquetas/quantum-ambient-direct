import sys
import unittest
from pathlib import Path
from queue import Queue
from threading import Event
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app
from mixer import PROFILES, Mix


class ProfileMenuTests(unittest.TestCase):
    def setUp(self):
        self.tray = app.Tray.__new__(app.Tray)
        self.tray.busy = False
        self.tray.auto = Event()
        self.tray.commands = Queue()
        self.tray.status = "Off"
        self.tray.mix = Mix()

    def choose(self, label, saved=Mix()):
        entries = []

        def select(*args):
            return next(i for _, _, i, text in entries if text == label)

        with (
            patch.object(app, "gui") as gui,
            patch.object(app, "FROZEN", False),
            patch.object(Mix, "load", return_value=saved),
            patch.object(Mix, "save", autospec=True) as save,
        ):
            gui.CreatePopupMenu.side_effect = iter(range(50, 60))
            gui.GetCursorPos.return_value = (1, 1)
            gui.AppendMenu.side_effect = lambda *args: entries.append(args)
            gui.TrackPopupMenu.side_effect = select
            self.tray.menu(1, 0, 0, app.wc.WM_RBUTTONUP)
            self.top = {text: flags for menu, flags, _, text in entries if menu == 50}
            self.saved = save.call_args_list
            return self.tray.commands.get_nowait()

    def test_profiles(self):
        for label, expected in [
            ("Music and surroundings", Mix()),
            ("In-person conversation", Mix(-12, -12, 0)),
            ("Voice chat", Mix(-6, 0, -3)),
        ]:
            self.assertEqual(self.choose(label), expected)
            self.assertEqual(self.saved, [call(expected)])
            self.assertTrue(self.top["Music and surroundings"] & app.wc.MF_CHECKED)
            self.assertFalse(any("dB" in title for title in self.top))
            self.assertTrue(self.tray.commands.empty())

    def test_previous_custom_mix_survives_preset_selection(self):
        custom = Mix(0, 0, 0)
        self.tray.mix = custom
        self.tray.mix = self.choose("In-person conversation")
        self.assertEqual(
            self.saved,
            [call(custom, "CustomMix"), call(PROFILES["In-person conversation"])],
        )
        self.assertTrue(self.top["Advanced mix (custom)"] & app.wc.MF_CHECKED)
        self.assertEqual(self.choose("Restore custom mix", custom), custom)
        self.assertTrue(self.top["In-person conversation"] & app.wc.MF_CHECKED)

    def test_advanced_changes_one_channel_and_reset_restores_default(self):
        self.tray.mix = PROFILES["Voice chat"]
        self.tray.mix = self.choose("-8 dB")
        self.assertEqual(self.tray.mix, Mix(-8, 0, -3))
        self.assertEqual(self.choose("Reset mix to defaults"), Mix())
