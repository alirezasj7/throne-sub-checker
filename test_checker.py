import base64
import os
import tempfile
import unittest
from pathlib import Path
import checker
import profiles


class Checks(unittest.TestCase):
    def test_formats(self):
        before = Path.cwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                folder = Path("raw")
                folder.mkdir()
                (folder / "a").write_bytes(
                    base64.b64encode(b"hy2://example@example.org:443")
                )
                (folder / "b").write_text(
                    "proxies:\n  - {type: anytls, server: example.org, port: 443, password: test}"
                )
                (folder / "c").write_text(
                    '{"outbounds":[{"type":"hysteria2","server":"example.org","server_port":443,"password":"example"}]}'
                )
                rows = profiles.extract()
                self.assertEqual(len(rows), 2)
                for o in rows:
                    self.assertEqual(profiles.parse(profiles.uri(o, "test")), o)
                self.assertIsNone(profiles.resolve("127.0.0.1"))
                with self.assertRaises(RuntimeError):
                    checker.save([(rows[0], 123, [1, 1, 1, 1, 0])], folder)
                checker.save([(rows[0], 123, [1, 1, 1, 1, 1])], folder)
                self.assertEqual(len((folder / "sub.txt").read_text().splitlines()), 1)
            finally:
                os.chdir(before)
