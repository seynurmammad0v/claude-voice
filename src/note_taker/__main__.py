"""Entry point for note-taker: python -m note_taker."""

import logging

from AppKit import NSApplication
from PyObjCTools import AppHelper

from note_taker.app import NoteTakerAppDelegate

logging.basicConfig(level=logging.DEBUG, format="%(name)s — %(message)s")
logger = logging.getLogger(__name__)


def main():
    """Bootstrap NSApplication and start the main event loop."""
    app = NSApplication.sharedApplication()
    delegate = NoteTakerAppDelegate.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
