"""A damaged UTF-16 import file is refused plainly, never a crash.

Excel "Unicode Text" exports are UTF-16. A truncated copy (an
interrupted download, a half-saved file) or a lone surrogate must
stop the import with a message naming UTF-16 and the fix, the same
way a Windows-1256 file without a choice is refused -- not leak a
raw codec error that the CLI reports as an unexpected internal
error and the screen shows as codec jargon.
"""

import pytest

from casebridge.errors import ValidationError
from casebridge.import_files import decode_csv_bytes

TEXT = "full_name\tlanguage\nSam Lee\ten\n"


def test_sound_utf16_still_decodes():
    assert decode_csv_bytes(b"\xff\xfe" + TEXT.encode("utf-16-le")) == TEXT
    assert decode_csv_bytes(b"\xfe\xff" + TEXT.encode("utf-16-be")) == TEXT
    assert decode_csv_bytes(TEXT.encode("utf-16-le")) == TEXT


@pytest.mark.parametrize(
    "data",
    [
        # BOM + truncated final character.
        b"\xff\xfe" + TEXT.encode("utf-16-le")[:-1],
        b"\xfe\xff" + TEXT.encode("utf-16-be")[:-1],
        # No BOM, truncated.
        TEXT.encode("utf-16-le")[:-1],
        # Lone surrogate after the BOM.
        b"\xff\xfe" + b"a\x00\x00\xd8b\x00",
    ],
)
def test_damaged_utf16_is_refused_by_name(data):
    with pytest.raises(ValidationError, match="UTF-16"):
        decode_csv_bytes(data)
