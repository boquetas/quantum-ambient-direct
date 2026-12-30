"""Collect redistribution notices from the exact installed wheels."""

from importlib.metadata import distribution
from pathlib import Path
import sys


def main():
    texts = [
        "Python",
        (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8"),
    ]
    for name in (
        "comtypes",
        "hidapi",
        "pycaw",
        "psutil",
        "pywin32",
        "pyinstaller",
        "packaging",
        "setuptools",
    ):
        dist = distribution(name)
        files = [
            f
            for f in dist.files
            if ".dist-info/" in str(f)
            and f.name.lower().startswith(("license", "copying"))
        ]
        if name == "hidapi":
            files = [f for f in files if f.name == "LICENSE-bsd.txt"]
        if name == "pywin32":
            files = [
                f
                for f in files
                if "/win32/License" in str(f) or "/com/License" in str(f)
            ]
        if not files:
            raise RuntimeError(name)
        texts.append(f"\n===== {name} {dist.version} =====")
        for f in files:
            texts.append(f.locate().read_text(encoding="utf-8", errors="replace"))
    Path("build").mkdir(exist_ok=True)
    Path("build/NOTICES.txt").write_text("\n".join(texts), encoding="utf-8")


if __name__ == "__main__":
    main()
