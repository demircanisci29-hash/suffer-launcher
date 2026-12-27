"""File operations that have to live with the file locks of Windows."""
from __future__ import annotations
import time


def patiently(action):
    """Windows refuses to replace, rename or delete a file that is open, and the metadata scan has every jar open for a moment.
    Try again for up to a third of a second before giving up."""
    for left in range(9, -1, -1):
        try:
            return action()
        except PermissionError:
            if not left:
                raise
            time.sleep(.035)
