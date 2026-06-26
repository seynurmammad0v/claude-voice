"""py2app build configuration for Note Taker."""

from setuptools import setup

APP = ["src/note_taker/__main__.py"]
DATA_FILES = [
    ("resources", ["resources/Info.plist", "resources/icon.icns", "resources/entitlements.plist"]),
]
OPTIONS = {
    "argv_emulation": False,
    "iconfile": "resources/icon.icns",
    "plist": "resources/Info.plist",
    "packages": ["whisper", "torch", "numpy"],
    "includes": ["objc", "Foundation", "AppKit", "Quartz"],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
