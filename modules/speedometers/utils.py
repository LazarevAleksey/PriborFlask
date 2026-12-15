import re


def _natural_key(s):
    if not s:
        return []
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(s))]