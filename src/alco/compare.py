'''
Comparison, decide increase, decrease, or no change.
'''

from typing import Optional


def classify_change(old: Optional[float], new: Optional[float], tolerance: float = 0.0005) -> str:
    if old is None and new is None:
        return "no_change"
    if old is None:
        return "added"
    if new is None:
        return "removed"

    if abs(new - old) <= tolerance:
        return "no_change"
    return "increase" if new > old else "decrease"
