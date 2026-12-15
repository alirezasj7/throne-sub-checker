import base64
import os
import tempfile
import unittest
from pathlib import Path
import checker
import profiles


class Checks(unittest.TestCase):
    def test_supplemental_sources(self):
        sources = (
            (checker.ROOT / "sources.txt").read_text(encoding="ascii").splitlines()
        )
        self.assertEqual(len(set(sources)), len(sources))
        self.assertTrue(any("/NiREvil/" in link for link in sources))
        self.assertTrue(
            all(
                link.startswith("https://raw.githubusercontent.com/")
                for link in sources
            )
        )
        base = "https://example.org/list"
        html = f"<pre><code>{base}\n{sources[0]}</code></pre>"
        self.assertEqual(checker.source_links(html), [base, *sources])
        with self.assertRaises(RuntimeError):
            checker.source_links("")

    def test_excluded_source_alias(self):
        from unittest.mock import patch

        link = "https://raw.githubusercontent.com/example/sub/main/all.txt"
        alias = "https://github.com/example/sub/raw/refs/heads/main/all.txt"
        keep = "https://example.org/keep"
        with tempfile.TemporaryDirectory() as d, patch.object(checker, "ROOT", Path(d)):
            (Path(d) / "sources.txt").write_text("")
            (Path(d) / "excluded.sha256").write_text(checker.source_id(link))
            page = f"<pre><code>{alias}\n{keep}</code></pre>"
            self.assertEqual(checker.source_links(page), [keep])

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
                checker.save([(rows[1], 100, [2] * 5)], folder)
                self.assertEqual(len(checker.include_previous(rows, folder)), 2)
                for _ in range(2):
                    checker.save([(rows[1], 110, [3] * 5)], folder)
                    lines = (folder / "sub.txt").read_text().splitlines()
                    self.assertEqual(len(lines), 2)
                    self.assertEqual(lines[1].count("Previous-"), 1)
                    self.assertIn(
                        "未复核", (folder / "report.csv").read_text(encoding="utf8")
                    )
                checker.save([(v, 123, [1] * 5) for v in rows], folder)
                self.assertNotIn("Previous-", (folder / "sub.txt").read_text())
            finally:
                os.chdir(before)
