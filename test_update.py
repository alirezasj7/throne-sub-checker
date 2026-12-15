import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import masque, update


class ManualUpdate(unittest.TestCase):
    def test_operator_routes(self):
        names = {item[-1] for item in masque.targets()}
        self.assertEqual(names, {"chatgpt.com", "grok.com"})
        self.assertEqual(
            {item[:3] for item in masque.targets() if item[-1] == "chatgpt.com"},
            {item[:3] for item in masque.targets() if item[-1] == "grok.com"},
        )

    def test_retention(self):
        self.assertEqual(len(set(masque.targets())), 134)
        self.assertIn((2, "162.159.198.32", 1701, "grok.com"), masque.targets())
        self.assertIn((2, "162.159.198.43", 1701, "chatgpt.com"), masque.targets())
        with tempfile.TemporaryDirectory() as d, patch("masque.sp.run"):
            root = Path(d)
            (root / "private").mkdir()
            a, b = masque.targets()[:2]
            seed = {"private_key": "never-publish"}
            masque.export(root, seed, [(a, [1] * 5), (b, [1] * 4)])
            masque.export(root, seed, [(b, [2] * 5)])
            report = (root / masque.REPORT).read_text(encoding="utf8")
            self.assertNotIn("never-publish", report)
            self.assertIn("未复核", report)
            self.assertEqual(
                len(
                    json.loads((root / "private/verified.json").read_text())[
                        "endpoints"
                    ]
                ),
                2,
            )
            with self.assertRaises(RuntimeError):
                masque.export(root, seed, [(b, [1, 1, 0, 1, 1])])
            self.assertEqual(report, (root / masque.REPORT).read_text(encoding="utf8"))

    @patch("update.ROOT", Path("test-no-release"))
    def test_partial(self):
        with patch(
            "update.sp.run",
            side_effect=[Mock(returncode=n) for n in [1, 0, 0, 1, 0, 0]],
        ) as run:
            with self.assertRaises(SystemExit):
                update.update(True)
            calls = [c.args[0] for c in run.call_args_list]
            self.assertEqual([c[-1] for c in calls[:2]], ["checker.py", "masque.py"])
            self.assertEqual(
                calls[2], ["git", "add", "--", "warp-sni.csv", "hiddify.txt"]
            )
            self.assertEqual(calls[-1], ["git", "push", "origin", "main"])
