"""Per-user preferences and reversible Windows playback attenuation."""

import time
import winreg
from dataclasses import dataclass, replace

ROOM = (0, -1, -3, -6, -12)
MEDIA = tuple(range(0, -19, -1))
KEY = r"Software\Boquetas\QuantumAmbientDirect"


@dataclass(frozen=True)
class Mix:
    game: int = 0
    chat: int = 0
    ambient: int = -1

    def __post_init__(self):
        if self.game not in MEDIA or self.chat not in MEDIA or self.ambient not in ROOM:
            raise ValueError("Invalid mix")

    @classmethod
    def load(cls, name="Mix"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                text, kind = winreg.QueryValueEx(key, name)
                if kind == winreg.REG_SZ:
                    game, chat, ambient = map(int, text.split(","))
                    return cls(game, chat, ambient)
        except (OSError, ValueError):
            pass
        return cls()

    def save(self, name="Mix"):
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(
                key, name, 0, winreg.REG_SZ, f"{self.game},{self.chat},{self.ambient}"
            )

    def updated(self, field, value):
        return replace(self, **{field: value})


PROFILES = {
    "Music and surroundings": Mix(),
    "In-person conversation": Mix(game=-12, chat=-12, ambient=0),
    "Voice chat": Mix(game=-6, chat=0, ambient=-3),
}


class Level:
    """Hold only an endpoint from this activation. A manual adjustment releases it."""

    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.original = endpoint.GetMasterVolumeLevel()
        self.scalar = endpoint.GetMasterVolumeLevelScalar()
        self.applied = self.original
        self.owned = (
            self.scalar <= 0.2001
        )  # Do not restore a high, initially muted output.
        self.offset = 0

    def unchanged(self):
        if (
            self.owned
            and abs(self.endpoint.GetMasterVolumeLevel() - self.applied) > 0.01
        ):
            self.owned = False
        return self.owned

    def adjust(self, offset):
        if offset not in MEDIA:
            raise ValueError("Invalid playback offset")
        if not self.unchanged() or self.offset == offset:
            return
        floor = self.endpoint.GetVolumeRange()[0]
        target = max(floor, self.original + offset)
        # Smaller attenuation and restoration increase volume gradually.
        while self.applied < target - 1.01:
            if not self.unchanged():
                return
            before = self.applied
            self.endpoint.SetMasterVolumeLevel(min(target, before + 1), None)
            self.applied = self.endpoint.GetMasterVolumeLevel()
            if self.applied <= before:
                break
            time.sleep(0.045)
        if not self.unchanged():
            return
        if offset == 0:
            self.endpoint.SetMasterVolumeLevelScalar(self.scalar, None)
        else:
            self.endpoint.SetMasterVolumeLevel(target, None)
        self.applied = self.endpoint.GetMasterVolumeLevel()
        self.offset = offset


class Playback:
    def __init__(self):
        self.levels = {}

    def start(self, outputs, mix):
        if self.levels:
            return
        if set(outputs) != {"game", "chat"}:
            raise RuntimeError("Missing Game or Chat")
        self.levels = {name: Level(volume) for name, volume in outputs.items()}
        try:
            self.update(mix)
        except Exception:
            self.finish()
            raise

    def update(self, mix):
        for name, level in self.levels.items():
            level.adjust(getattr(mix, name))

    def finish(self):
        levels, self.levels = self.levels, {}
        errors = []
        for level in levels.values():
            try:
                level.adjust(0)
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise RuntimeError("Check Windows levels after disconnect") from errors[0]
