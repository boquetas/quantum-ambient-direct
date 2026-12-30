import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import device as dev
from mixer import ROOM, Mix, Playback


class Endpoint:
    def __init__(self, db):
        self.db = db
        self.writes = []

    def GetMasterVolumeLevel(self):
        return self.db

    def GetMasterVolumeLevelScalar(self):
        return (self.db + 74) / 74

    def GetVolumeRange(self):
        return (-74, 0, 1)

    def SetMasterVolumeLevel(self, db, _):
        self.db = db
        self.writes.append(db)

    def SetMasterVolumeLevelScalar(self, scalar, _):
        self.SetMasterVolumeLevel(scalar * 74 - 74, None)


class TestMix(unittest.TestCase):
    def setUp(self):
        self.game = Endpoint(-24)
        self.chat = Endpoint(-28)
        self.outputs = dict(game=self.game, chat=self.chat)
        self.play = Playback()
        timer = patch("mixer.time.sleep")
        timer.start()
        self.addCleanup(timer.stop)

    def test_independent_live_mix(self):
        self.play.start(self.outputs, Mix(-6, -3))
        self.assertEqual((self.game.db, self.chat.db), (-30, -31))
        self.play.update(Mix(-12, -3))
        self.assertEqual((self.game.db, self.chat.db), (-36, -31))
        self.play.update(Mix(-2, 0))
        self.assertEqual((self.game.db, self.chat.db), (-26, -28))
        self.play.finish()
        self.assertEqual((self.game.db, self.chat.db), (-24, -28))
        self.assertLessEqual(max(self.game.writes), -24)

    def test_unchanged_default(self):
        self.play.start(self.outputs, Mix())
        self.play.finish()
        self.assertFalse(self.game.writes or self.chat.writes)

    def test_external_change_wins(self):
        self.play.start(self.outputs, Mix(-6, -6))
        self.game.db = -44
        self.play.update(Mix(-1, -1))
        self.play.finish()
        self.assertEqual((self.game.db, self.chat.db), (-44, -28))

    def test_clamp_and_high_output(self):
        self.game.db = -69
        self.chat.db = 0
        self.play.start(self.outputs, Mix(-18, -18))
        self.assertEqual(self.chat.db, -18)
        self.assertEqual(self.game.db, -74)
        self.play.finish()
        self.assertEqual(self.game.db, -69)
        self.assertEqual(self.chat.db, 0)

    def test_full_volume_default_never_writes(self):
        self.game.db = self.chat.db = 0
        self.play.start(self.outputs, Mix())
        self.play.finish()
        self.assertFalse(self.game.writes or self.chat.writes)

    def test_invalid(self):
        for args in [(1, 0, -1), (-19, 0, -1), (0, 0, 1), (0, 0, -4), (0, 2, 0)]:
            with self.assertRaises(ValueError):
                Mix(*args)

    def test_preferences(self):
        with (
            patch("mixer.winreg.OpenKey", return_value=nullcontext(123)),
            patch("mixer.winreg.QueryValueEx") as query,
        ):
            query.return_value = ("-4,-8,-3", 1)
            self.assertEqual(Mix.load(), Mix(-4, -8, -3))
            query.return_value = ("5,-6,9", 1)
            self.assertEqual(Mix.load(), Mix())

    def test_gain_ack(self):
        for gain in ROOM:
            raw = (gain * 100).to_bytes(2, "little", signed=True).hex()
            dev.confirmed_gain = None
            dev.log(
                0,
                f"SetAncPassThruGainCmd respParser() packet: 0x80055B0800060E000F{raw}0000".encode(),
                0,
            )
            self.assertEqual(dev.confirmed_gain, gain)

    def test_retune(self):
        api = Mock()
        device = Mock()
        with (
            patch.object(dev, "connection", return_value=nullcontext((api, 1))),
            patch.object(dev, "eligible", return_value=True),
            patch.object(dev, "read", return_value=b"E\x02"),
        ):
            for gain in ROOM:
                self.assertTrue(
                    dev.activate(
                        device,
                        {},
                        2,
                        lambda: True,
                        lambda: True,
                        Mock(),
                        gain,
                        retune=True,
                    )
                )
                _, setting, save = api.SetAncSettingsEx.call_args.args
                self.assertEqual((setting.room, save), (gain, 0))
        device.send_feature_report.assert_not_called()
