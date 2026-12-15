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

    def test_channel_pages(self):
        from unittest.mock import patch
        from io import BytesIO

        pages = [
            BytesIO(
                b'<div data-post="Hy2_F/9">hy2://x@example.org:443?a=1&amp;b=2</div><a href="/s/Hy2_F?before=9">'
            ),
            BytesIO(b'<div data-post="Hy2_F/7">anytls://y@example.org:443</div>'),
        ]
        with patch("urllib.request.urlopen", side_effect=pages):
            latest, lines = checker.channel_feed(7)
        self.assertEqual(latest, 9)
        self.assertEqual(len(lines), 2)
        self.assertIn("&b=2", lines[0])

    def test_history(self):
        from unittest.mock import patch

        uri = "hy2://demo@example.org:443"

        def failed(items):
            checker.probe.L = items
            return []

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(checker, "ROOT", Path(d)),
            patch.object(checker, "CHANNELS", ("Hy2_F",)),
            patch.object(
                checker, "collect", side_effect=lambda: [profiles.parse(uri + "#other")]
            ),
            patch.object(checker.probe, "L", []),
            patch.object(checker, "test", side_effect=failed) as test,
            patch.object(
                checker,
                "channel_feed",
                side_effect=[
                    (9, [uri + "#one"]),
                    (10, [uri + "#two"]),
                    (11, [uri + "0"]),
                    OSError(),
                ],
            ) as feed,
        ):
            checker.refresh()
            checker.refresh()
            self.assertEqual(test.call_count, 1)
            checker.refresh()
            self.assertEqual(test.call_count, 2)
            self.assertEqual(test.call_args.args[0][0]["server_port"], 4430)
            checker.refresh()
            feed.assert_called_with(11, "Hy2_F")
            self.assertNotIn(
                "demo", (Path(d) / "private/main-history.json").read_text()
            )

    def test_channel_checkpoints(self):
        import json
        from unittest.mock import patch

        def read(cursor, name):
            if name == "dns68":
                raise OSError()
            self.assertEqual(cursor, 831)
            return 832, []

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(checker, "ROOT", Path(d)),
            patch.object(checker, "collect", return_value=[]),
            patch.object(checker, "CHANNELS", ("Hy2_F", "dns68")),
            patch.object(checker, "channel_feed", side_effect=read),
        ):
            cache = Path(d) / "private/main-history.json"
            cache.parent.mkdir()
            cache.write_text(json.dumps({"channel": 831, "channels": {"dns68": 81}}))
            checker.refresh()
            self.assertEqual(
                json.loads(cache.read_text())["channels"], {"Hy2_F": 832, "dns68": 81}
            )

    def test_paste_scope(self):
        from unittest.mock import patch
        from io import BytesIO
        import base64

        uri = "hy2://demo@example.org:443"
        link = "https://pastee.dev/r/abcdefgh/0"
        with patch("urllib.request.build_opener") as opener:
            fetch = opener.return_value.open
            fetch.return_value = BytesIO(base64.b64encode(uri.encode()))
            self.assertEqual(
                list(
                    checker.paste_links(
                        f"{link} {link} https://example.org/r/abcdefgh/0"
                    )
                ),
                [uri],
            )
            fetch.assert_called_once_with(link, timeout=8)

    def test_hysteria_stability(self):
        from unittest.mock import patch

        with patch("probe.time.sleep"), patch("probe.fetch", side_effect=[1, 1, 0]):
            self.assertEqual(checker.probe.stable_downloads(1, None, 1234), 0)
        with (
            patch("probe.time.sleep") as sleep,
            patch("probe.fetch", return_value=2) as fetch,
        ):
            self.assertEqual(checker.probe.stable_downloads(1, None, 1234), 1)
            self.assertEqual(fetch.call_count, 7)
            sleep.assert_any_call(50)
        with (
            patch("probe.time.sleep"),
            patch("probe.fetch", return_value=2),
            patch("probe.time.monotonic", side_effect=[0, 7]),
        ):
            self.assertEqual(checker.probe.stable_downloads(1, None, 1234), 0)

    def test_stability_filter_preserves_other_protocols(self):
        from unittest.mock import patch

        items = [
            {"type": t, "server": "example.org"}
            for t in ("hysteria2", "anytls", "hysteria")
        ]

        def batch(indices, n, request=None):
            if request is None:
                return {i: 1 for i in indices}
            self.assertIs(request, checker.probe.stable_downloads)
            self.assertEqual(set(indices), {0, 2})
            return {0: 0, 2: 1}

        with (
            patch("profiles.resolve", return_value="1.1.1.1"),
            patch("probe.batch", side_effect=batch),
            patch("probe.L", []),
            patch("probe.ips", {}),
        ):
            rows = checker.test(items)
            self.assertEqual({row[0]["type"] for row in rows}, {"anytls", "hysteria"})
            self.assertTrue(all(len(row[2]) == 5 for row in rows))
