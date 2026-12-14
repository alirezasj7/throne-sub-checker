import sys, subprocess as sp
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def update(publish=False):
    files = []
    failed = []
    for script, outputs in [
        ("checker.py", ["sub.txt", "report.csv"]),
        ("masque.py", ["warp-sni.csv", "hiddify.txt"]),
    ]:
        result = sp.run([sys.executable, "-u", script], cwd=ROOT, check=False)
        if result.returncode:
            failed.append(script)
        else:
            files.extend(outputs)
            if script == "masque.py" and (ROOT / "private/release-key.sha256").exists():
                result = sp.run(
                    [sys.executable, "-u", "release_pair.py"], cwd=ROOT, check=False
                )
                if result.returncode:
                    failed.append("release_pair.py")
                else:
                    files.extend(["throne.json", "hiddify.json"])
    if publish and files:

        def git(*args, check=True):
            return sp.run(["git", *args], cwd=ROOT, check=check)

        git("add", "--", *files)
        if git("diff", "--cached", "--quiet", "--", *files, check=False).returncode:
            git(
                "commit",
                "-m",
                "更新两组测量记录",
                "--",
                *files,
            )
        git("push", "origin", "main")
    if failed:
        raise SystemExit("No fresh results for " + ", ".join(failed))


if __name__ == "__main__":
    import msvcrt

    with open(ROOT / ".update.lock", "a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        update("--publish" in sys.argv)
