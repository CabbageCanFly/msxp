"""Plain data contracts shared by OCR, CLI and future persistence code."""

from dataclasses import dataclass, field
import math
import re

from .parsing import MAX_LEVEL

PLACEHOLDER_CHARACTER = 'PendingOCR'  # Reserved internal identity until name verification.
SPLIT_W = re.compile('[WwVv][Vv]')


def same_character_name(left, right):
    return isinstance(left, str) and isinstance(right, str) and left.casefold() == right.casefold()


def one_letter_off(left, right):
    """One letter changed, added or dropped, ignoring case (ChorA for CharA, harA for CharA); never the same name."""
    if not (isinstance(left, str) and isinstance(right, str)):return False
    a, b = sorted((left.casefold(), right.casefold()), key=len)
    if a == b or len(b) - len(a) > 1:return False
    if len(a) == len(b):return sum(x != y for x, y in zip(a, b)) == 1
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


TINY_STEP = 90  # HP-to-MP pixels. Below this status text is ~6 px tall or badly squeezed; most HUDs start near 100.


LOOKALIKES = str.maketrans('1l4085', 'iiaoss')


def nearly_spells(text, name):
    """Tiny HUD text: the same name or one letter off, also when letters read as the digits they look like (4 for A, 0 for o)."""
    if not (isinstance(text, str) and isinstance(name, str)):return False
    folded = [n.casefold().translate(LOOKALIKES) for n in (text, name)]
    return same_character_name(text, name) or one_letter_off(text, name) or folded[0] == folded[1] or one_letter_off(*folded)


def saved_spelling(text, saved):
    """The one saved name this read nearly spells; None when several could match."""
    found = {n.casefold(): n for n in saved if nearly_spells(text, n)}
    return next(iter(found.values())) if len(found) == 1 else None


def split_w(text):
    """The status font's W has a split middle that OCR can read as "Wv" or "vv"."""
    return SPLIT_W.sub('W', text)


@dataclass(frozen=True)
class Region:
    """Normalized rectangle in its input image; coordinates are in [0, 1]."""

    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self):
        if not (0 <= self.x0 < self.x1 <= 1 and 0 <= self.y0 < self.y1 <= 1):
            raise ValueError("ROI must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1")

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        return (int(self.x0 * width), int(self.y0 * height),
                math.ceil(self.x1 * width), math.ceil(self.y1 * height))


@dataclass(frozen=True)
class Reading:
    level: int
    current_exp: int
    percentage: float


def reading_errors(reading: Reading) -> list[str]:
    errors = []
    if type(reading.level) is not int or not 1 <= reading.level <= MAX_LEVEL:
        errors.append("level_out_of_range")
    if type(reading.current_exp) is not int or not 0 <= reading.current_exp <= 2**63 - 1:
        errors.append("exp_out_of_range")
    if (type(reading.percentage) not in (int, float)
            or not math.isfinite(reading.percentage) or not 0 <= reading.percentage < 100):
        errors.append("percentage_out_of_range")
    if reading.current_exp == 0 and reading.percentage != 0:
        errors.append("zero_exp_with_nonzero_percentage")
    return errors


@dataclass
class Recognition:
    status: str
    reading: Reading | None = None
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)
    raw: dict[str, list[dict]] = field(default_factory=dict)
    regions: dict[str, Region] = field(default_factory=dict)

