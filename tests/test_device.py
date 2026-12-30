import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app
import device as dev


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.d = Mock()
        self.mode = 2
        self.api = Mock()
        self.x = {}
        self.values = {0x51: dev.FIRMWARE, 0x68: b"h\x01", 0x5C: b"\\\0", 0x67: b"g\0"}
        self.d.get_feature_report.side_effect = lambda r, n: (
            bytes([r, self.mode]) if r == 0x45 else self.values[r]
        )

        def send(b):
            self.assertEqual(b, b"F\0")
            self.mode = 0
            return 2

        self.d.send_feature_report.side_effect = send

        def apply(h, s, save):
            self.assertEqual(
                (h, s.mode, s.option, s.anc, s.room, save), (1, 4, 0, 0, -1, 0)
            )
            self.mode = 2
            dev.ready.set()

        self.api.SetAncSettingsEx.side_effect = apply

    def activate(self, expected=2, outputs_ready=lambda: True, enabled=lambda: True):
        with (
            patch.object(dev, "connection", return_value=nullcontext((self.api, 1))),
            patch.object(dev.time, "sleep"),
        ):
            dev.activate(
                self.d, self.x, expected, outputs_ready, enabled, lambda msg: None
            )

    def test_button(self):
        self.activate()
        self.d.send_feature_report.assert_called_once()
        self.api.SetAncSettingsEx.assert_called_once()

    def test_manual(self):
        self.mode = 0
        self.activate(0)
        self.d.send_feature_report.assert_not_called()
        self.api.SetAncSettingsEx.assert_called_once()

    def test_live_microphone_button(self):
        self.values[0x67] = bytes([0x67, 1])

        def apply(h, settings, save):
            self.assertEqual((h, save), (1, 0))
            self.mode = 2 if settings.mode == 4 else 0
            dev.ready.set()

        self.api.SetAncSettingsEx.side_effect = apply
        self.activate()
        self.d.send_feature_report.assert_not_called()
        calls = self.api.SetAncSettingsEx.call_args_list
        self.assertEqual([c.args[1].mode for c in calls], [0, 4])

    def test_live_microphone_off_requires_readback(self):
        self.values[0x67] = bytes([0x67, 1])
        self.api.SetAncSettingsEx.side_effect = lambda *args: dev.ready.set()
        with (
            patch.object(dev, "connection", return_value=nullcontext((self.api, 1))),
            patch.object(dev.time, "sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Off not confirmed"):
                dev.turn_off(self.d, self.x)
        self.d.send_feature_report.assert_not_called()
        self.assertEqual(self.api.SetAncSettingsEx.call_args.args[1].mode, 0)

    def test_live_microphone_manual(self):
        self.values[0x67] = bytes([0x67, 1])
        self.mode = 0
        self.activate(0)
        self.d.send_feature_report.assert_not_called()
        self.api.SetAncSettingsEx.assert_called_once()

    def test_live_microphone_still_requires_outputs_and_no_sidetone(self):
        self.values[0x67] = bytes([0x67, 1])
        self.activate(outputs_ready=lambda: False)
        self.values[0x5C] = bytes([0x5C, 1])
        self.activate()
        self.d.send_feature_report.assert_not_called()
        self.api.SetAncSettingsEx.assert_not_called()

    def test_echo(self):
        self.assertTrue(dev.new_press(0, b"\x02\x02", 2))
        self.assertTrue(dev.new_press(1, b"\x02\x02", 2))
        self.assertFalse(dev.new_press(2, b"\x02\x02", 2))
        self.assertFalse(dev.new_press(0, b"\x02\x02", 1))
        self.assertFalse(dev.new_press(0, b"\x06\x02", 2))

    def test_reject(self):
        self.activate(outputs_ready=lambda: False)
        self.activate(enabled=lambda: False)
        self.activate(expected=1)
        for key in self.values:
            with patch.dict(self.values, {key: bytes([key, 99]) + bytes(11)}):
                self.activate()
        self.d.send_feature_report.assert_not_called()
        self.api.SetAncSettingsEx.assert_not_called()

    def test_cancel_during_setup(self):
        self.activate(enabled=Mock(side_effect=[True, False]))
        self.d.send_feature_report.assert_not_called()

    def test_short_or_wrong_report(self):
        self.d.get_feature_report.side_effect = None
        for data in (b"", b"E", b"F\x00"):
            self.d.get_feature_report.return_value = data
            with self.assertRaises(IOError):
                dev.read(self.d, 0x45)
        with self.assertRaises(ValueError):
            dev.read(self.d, 0x46)

    def test_no_retry_after_failed_off(self):
        self.d.send_feature_report.side_effect = lambda b: 2
        with self.assertRaises(RuntimeError):
            self.activate()
        self.api.SetAncSettingsEx.assert_not_called()

    def test_endpoints(self):
        def endpoint(name):
            x = Mock(id="{0.0.0.0000}", FriendlyName="JBL Quantum910 Wireless " + name)
            x.state.value = 1
            x.EndpointVolume.GetMute.return_value = False
            x.EndpointVolume.GetMasterVolumeLevelScalar.return_value = 0.20
            return x

        game, chat = endpoint("Game"), endpoint("Chat")
        with patch.object(
            app.AudioUtilities, "GetAllDevices", return_value=[game, chat]
        ):
            for level in (0.0, 0.20, 0.21, 0.56, 1.0):
                game.EndpointVolume.GetMasterVolumeLevelScalar.return_value = level
                chat.EndpointVolume.GetMasterVolumeLevelScalar.return_value = level
                self.assertTrue(app.outputs_ready())
            game.EndpointVolume.GetMute.return_value = True
            self.assertTrue(app.outputs_ready())
            chat.state.value = 2
            self.assertFalse(app.outputs_ready())
