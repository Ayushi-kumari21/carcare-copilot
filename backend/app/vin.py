"""VIN helpers. Every real VIN has a check digit at position 9."""
import re

_VALUES = {
    **{str(d): d for d in range(10)},
    **dict(zip("ABCDEFGH", range(1, 9))),
    **dict(zip("JKLMN", range(1, 6))),
    "P": 7, "R": 9,
    **dict(zip("STUVWXYZ", range(2, 10))),
}
_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
_VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")   # VINs never use I, O or Q


def check_digit(vin: str) -> str:
    """The correct 9th character for this VIN ('0'-'9' or 'X')."""
    total = sum(_VALUES[c] * w for c, w in zip(vin.upper(), _WEIGHTS))
    rem = total % 11
    return "X" if rem == 10 else str(rem)


def is_valid_vin(vin: str) -> bool:
    vin = vin.upper()
    return bool(_VIN_RE.match(vin)) and vin[8] == check_digit(vin)


def with_check_digit(vin: str) -> str:
    """Return the VIN with position 9 replaced by the correct check digit."""
    vin = vin.upper()
    vin = vin[:8] + "0" + vin[9:]
    return vin[:8] + check_digit(vin) + vin[9:]
