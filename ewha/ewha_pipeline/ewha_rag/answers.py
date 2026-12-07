"""Read multiple-choice options and Solar answer tags."""

import re
from typing import NamedTuple


OPTION_LETTERS = "ABCDEFGHIJ"
OPTION_MARKER = re.compile(r"(?:^|\s|\|)\(([A-J])\)")
ANSWER_TAG = re.compile(r"\[ANSWER\]:[ \t]*\(([A-Z])\)")
API_ERROR_PREFIX = "[ERROR]"


class Answer(NamedTuple):
    choice: str | None
    status: str
    format_valid: bool = False


def option_letters(prompt):
    found = set(OPTION_MARKER.findall(prompt))
    letters = []
    for letter in OPTION_LETTERS:
        if letter not in found:
            break
        letters.append(letter)
    return letters or list("ABCD")


def read_answer(text, letters=OPTION_LETTERS):
    """Read one answer tag and report the final-line format separately."""
    if not isinstance(text, str) or not (text := text.strip()):
        return Answer(None, "empty_response")
    if text.startswith(API_ERROR_PREFIX):
        return Answer(None, "api_error")
    match = ANSWER_TAG.search(text)
    if match is None or text.count("[ANSWER]") != 1:
        return Answer(None, "invalid_tag")
    choice = match.group(1)
    format_valid = text.splitlines()[-1].strip() == f"[ANSWER]: ({choice})"
    if choice == "X":
        return Answer(None, "abstained", format_valid)
    if choice not in letters:
        return Answer(None, "invalid_choice", format_valid)
    return Answer(choice, "answered", format_valid)


def parse_answer(text, letters=OPTION_LETTERS):
    return read_answer(text, letters).choice
