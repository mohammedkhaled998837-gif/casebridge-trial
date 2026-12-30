"""Reader defect: a mistyped import encoding must be refused by name.

``--encoding undefined`` is a plausible typo a staff member can type
on the first import command. Python's ``undefined`` codec raises
``UnicodeError`` (not ``LookupError``), so the refusal in
``decode_csv_bytes`` missed it and the command crashed as an
unexpected internal error instead of naming the encoding choice.
"""

import pytest

from casebridge.errors import ValidationError
from casebridge.import_files import decode_csv_bytes


def test_undefined_encoding_is_refused_by_name_not_a_crash() -> None:
    with pytest.raises(ValidationError, match="undefined"):
        decode_csv_bytes(b"name\nSam Lee\n", "undefined")


def test_encoding_with_invisible_control_character_is_refused_by_name() -> None:
    # A forged form value such as "utf-8\x00" reaches bytes.decode,
    # which raises a raw ValueError ("embedded null character")
    # instead of a codec error. The refusal must name the encoding
    # choice and import nothing, without echoing the invisible
    # character back into the message.
    with pytest.raises(ValidationError, match="encoding") as caught:
        decode_csv_bytes(b"name\nSam Lee\n", "utf-8\x00")
    assert "\x00" not in str(caught.value)
    assert "nothing was imported" in str(caught.value)
