"""Two-number sums, spoken or typed. The small model gets these wrong when it has tools."""

from __future__ import annotations

import re

from ..tools import Capability, Said

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
          "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {w: 10 * i for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_SCALES = {"thousand": 1000, "lakh": 100_000, "million": 1_000_000, "crore": 10_000_000}
_OPERATIONS = {"plus": "+", "+": "+", "minus": "-", "-": "-", "times": "*", "x": "*", "*": "*",
               "multiplied by": "*", "into": "*", "divided by": "/", "over": "/", "/": "/"}
_SUM = re.compile(
    r"\s*(?:(?:hey |ok |okay )?adam[,!]? )?(?:(?:what(?:'?s| is)?|calculate|how much is)\s+)?"
    r"(.+?)\s*(?<![a-z])"
    r"(plus|minus|times|multiplied by|divided by|into|over|x|[+*/-])(?![a-z])\s*(.+?)[\s?.!]*",
    re.IGNORECASE)


def number(text: str) -> float | None:
    """The value of "7", "twenty seven" or "a hundred and five"; None if it is not one number."""
    text = text.lower().replace(",", "").strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    words = [w for w in re.split(r"[\s-]+", text) if w != "and"]
    if words[:1] == ["a"] and words[1:2] and (words[1] == "hundred" or words[1] in _SCALES):
        words[0] = "one"
    total = group = 0
    last = None  # the size of the previous word, so that "seven eleven" is refused
    for word in words:
        if word in _UNITS:
            value = _UNITS.index(word)
            if last == "unit" or (last == "ten" and value > 9):
                return None
            group, last = group + value, "unit"
        elif word in _TENS:
            if last in ("unit", "ten"):
                return None
            group, last = group + _TENS[word], "ten"
        elif word == "hundred" and 0 < group < 100:
            group, last = group * 100, "hundred"
        elif word in _SCALES and group:
            total, group, last = total + group * _SCALES[word], 0, "scale"
        else:
            return None
    return float(total + group) if words else None


def capabilities(context) -> list[Capability]:
    def asked(said: str) -> list[dict]:
        found = _SUM.fullmatch(said)
        if not found or number(found[1]) is None or number(found[3]) is None:
            return []
        return [{"first": found[1], "operation": _OPERATIONS[found[2].lower()], "second": found[3]}]

    def calculate(first: str, operation: str, second: str) -> Said:
        a, b = number(first), number(second)
        if operation == "/" and b == 0:
            return Said("You can't divide by zero.")
        value = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
                 "/": lambda: a / b}[operation]()
        return Said(f"{round(value, 4):.4f}".rstrip("0").rstrip(".") + ".")

    text = {"type": "string"}
    return [Capability("calculate", "Work out a sum.", calculate,
                       {"first": text, "operation": text, "second": text},
                       ("first", "operation", "second"), intercept=asked, hidden=True)]
