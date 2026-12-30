"""A text as MATLAB source, for every writer of check scripts. A line break or another control character cannot stand between the quotes of a character vector:
it is written by its code beside them, so the setting reaches the block as it was sent."""
import re


def quoted(text):
    parts = [p for p in re.split(r"([\x00-\x1f\x7f])", text) if p]
    if all(p.isprintable() or len(p) > 1 for p in parts):
        return "'" + text.replace("'", "''") + "'"
    return "[" + " ".join("char(%d)" % ord(p) if len(p) == 1 and not p.isprintable() else "'" + p.replace("'", "''") + "'" for p in parts) + "]"
