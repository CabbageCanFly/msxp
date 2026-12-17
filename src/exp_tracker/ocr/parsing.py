"""Strict HUD text parsing. Never substitute likely digits or sample answers."""

import re

# MapleStory Classic's client defines EXP only through level 99, so 100 is the highest reachable level;
# a higher badge is another game (e.g. a private server) or a misread (docs/exp-validity-level-policy.md).
MAX_LEVEL = 100


def parse_level(text: str) -> int | None:
    text = re.sub(r"\s+", "", text.upper())
    match = re.fullmatch(r"(?:LV[.:]?)?(\d{1,3})", text)
    return int(match[1]) if match and 1 <= int(match[1]) <= MAX_LEVEL else None


def parse_exp(text: str) -> tuple[int, float] | None:
    text = re.sub(r"\s+", "", text.upper())
    # Commas may be absent; malformed grouping or a missing decimal point is rejected.
    match = re.fullmatch(
        r"(?:EXP[.:]?)?([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:\.[0-9]{3})+)"
        r"[\[(](\d{1,3}\.\d{2})%[\])]", text
    )
    if not match:
        return None
    return int(match[1].replace(",", "").replace(".", "")), float(match[2])

