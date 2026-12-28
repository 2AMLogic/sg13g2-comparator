"""The Row 4a and 5b CLIs must reject encoding errors before writing either report."""
import codecs
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_row4a_table as row4a  # noqa: E402
import test_row5b_table as row5b  # noqa: E402


class RowTableEncoding(unittest.TestCase):
    def test_invalid_envelope_encoding_refuses_both_outputs(self):
        for fixture in (row4a, row5b):
            script = fixture.mqt.__file__
            text = json.dumps(fixture.envelope(fixture.grid_rows()))
            utf8 = text.encode("utf-8")
            cases = (
                ("raw surrogate", b'{"note":"\xed\xa0\x80",' + utf8[1:], "UnicodeDecodeError"),
                ("UTF-8 BOM", codecs.BOM_UTF8 + utf8, "Unexpected UTF-8 BOM"),
                ("UTF-16", text.encode("utf-16"), "UnicodeDecodeError"),
            )
            for name, data, error in cases:
                with self.subTest(script=script, encoding=name), tempfile.TemporaryDirectory() as tmp:
                    source = Path(tmp) / "envelope.json"
                    source.write_bytes(data)
                    result = subprocess.run([sys.executable, "-X", "utf8", "-B", script, source, Path(tmp) / "out"],
                                            capture_output=True, text=True, timeout=120)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(error, result.stderr)
                    self.assertEqual(list(Path(tmp).iterdir()), [source])


if __name__ == "__main__":
    unittest.main()
