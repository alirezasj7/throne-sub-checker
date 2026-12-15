import concurrent.futures as cf
import csv
import datetime
import hashlib
import html
import json
import os
import random
import re
import statistics
import subprocess as sp
import sys
import tempfile
import urllib.parse as url
from pathlib import Path

import probe
import profiles

ROOT = Path(__file__).resolve().parent
INDEX = "https://mehdirzfx.github.io/v2ray-sub/"
HOSTS = set(
    "mehdirzfx.github.io raw.githubusercontent.com github.com cdn.jsdelivr.net gh-proxy.com proxypool.link shadowmere.xyz v2.alicivil.workers.dev 66.42.50.118".split()
)


def network():
    script = """$r=Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object {$_.RouteMetric+$_.InterfaceMetric} | Select-Object -First 1
 $ip=Get-NetIPAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4 | Where-Object AddressState -eq Preferred | Select-Object -First 1
 [Console]::OutputEncoding=[Text.Encoding]::UTF8
 @($r.InterfaceAlias,$ip.IPAddress)|ConvertTo-Json -Compress"""
    return json.loads(
        sp.check_output(
            ["powershell.exe", "-NoProfile", "-Command", script], encoding="utf-8-sig"
        )
    )


def download(link, dest):
    if link.startswith("https://github.com/") and "/raw/refs/" in link:
        link = link.replace(
            "https://github.com/", "https://raw.githubusercontent.com/"
        ).replace("/raw/refs/", "/refs/")
    a = url.urlsplit(link)
    if (
        a.hostname not in HOSTS
        or a.username
        or (a.scheme != "https" and link != "http://66.42.50.118:12580/clash/proxies")
    ):
        return False
    for source in [local_ip, None]:
        cmd = [
            "curl.exe",
            "-q",
            "-fs",
            "--connect-timeout",
            "9",
            "--max-time",
            "120",
            "--max-filesize",
            "120000000",
            "-o",
            str(dest),
            "-w",
            "%{http_code}",
        ]
        if source:
            cmd += ["--interface", source]
        r = sp.run(cmd + ["--", link], stdout=sp.PIPE)
        if (
            not r.returncode
            and r.stdout == b"200"
            and dest.exists()
            and dest.stat().st_size
        ):
            return True
        dest.unlink(missing_ok=True)
    return False


def source_identity(link):
    return (
        link.replace("/refs/heads/", "/")
        .replace("https://github.com/", "https://raw.githubusercontent.com/")
        .replace("/raw/main/", "/main/")
    )


def source_id(link):
    return hashlib.sha256(source_identity(link).encode("utf8")).hexdigest()


def source_links(s):
    links = list(
        dict.fromkeys(
            html.unescape(x)
            for block in re.findall("<pre[^>]*><code[^>]*>(.*?)</code>", s, re.S)
            for x in re.findall(r'https?://[^\s<>"]+', block)
        )
    )
    if not links:
        raise RuntimeError("No sources")

    seen = {source_identity(link) for link in links}
    for link in (ROOT / "sources.txt").read_text(encoding="utf8").splitlines():
        link = link.strip()
        if not link or link.startswith("#"):
            continue
        if not link.startswith("https://raw.githubusercontent.com/") or "?" in link:
            raise ValueError("Only public GitHub sources are allowed")
        if source_identity(link) not in seen:
            links.append(link)
            seen.add(source_identity(link))
    excluded = set((ROOT / "excluded.sha256").read_text(encoding="ascii").splitlines())
    active = [link for link in links if source_id(link) not in excluded]
    if not active:
        raise RuntimeError("No active sources")
    return active


CHANNELS = (
    "Hy2_F",
    "SOSkeyNET",
    "dns68",
    "wxdy666",
    "exclavevpn",
    "oneclickvpnkeys",
    "prrofile_purple",
    "LonUp_M",
    "airfield1972",
    "HamyarVpnProxy",
    "sorenab2",
    "SylphNet",
    "SSRSUB",
    "ZDYZ2",
    "CAA_V2ray",
    "daily_free_vpn",
)


def paste_links(page):
    import base64
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    urls = dict.fromkeys(
        re.findall(r'https://pastee\.dev/r/[a-zA-Z0-9]{6,32}/0(?=[\s"<>]|$)', page)
    )
    for address in urls:
        try:
            with opener.open(address, timeout=8) as response:
                data = response.read(2000001)
            if len(data) > 2000000:
                continue
            if b"://" not in data[:500]:
                data = base64.urlsafe_b64decode(data + b"===")
            yield from (
                m[0] for m in profiles.pat.finditer(data.decode("utf8", "replace"))
            )
        except (OSError, ValueError) as exc:
            print("dns68 feed skipped", type(exc).__name__)


def channel_feed(cursor, name="Hy2_F"):
    import urllib.request

    if name not in CHANNELS:
        raise ValueError("Unknown channel")
    base = "https://t.me/s/" + name
    latest = cursor
    before = None
    lines = []
    pages = 0
    while True:
        address = base if before is None else f"{base}?before={before}"
        with urllib.request.urlopen(address, timeout=18) as response:
            page = response.read(8000000).decode("utf8")
        parts = re.split(
            r'data-post="' + re.escape(name) + r'/(\d+)"', page, flags=re.I
        )
        ids = list(map(int, parts[1::2]))
        if not ids or (before and min(ids) >= before):
            raise ValueError("Invalid channel page")
        latest = max(latest, max(ids))
        pages += 1
        text = html.unescape(" ".join(parts[2::2]))
        lines.extend(
            m[0]
            for m in profiles.pat.finditer(re.sub(r"[\u200b\u200e\u200f]", " ", text))
        )
        if name == "dns68":
            new = " ".join(
                block for post, block in zip(ids, parts[2::2]) if post > cursor
            )
            lines.extend(paste_links(new))
        if (
            min(ids) <= cursor
            or (not cursor and pages >= (1 if name == "dns68" else 6))
            or not re.search(
                r'href="/s/' + re.escape(name) + r'\?before=\d+"', page, re.I
            )
        ):
            return latest, lines
        before = min(ids)


def read_channel(name, cursor):
    try:
        return channel_feed(cursor, name)
    except (OSError, ValueError) as exc:
        print(name, "unavailable, checkpoint retained", type(exc).__name__)
        return cursor, []


def fingerprint(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def refresh():
    cache = ROOT / "private" / "main-history.json"
    cache.parent.mkdir(exist_ok=True)
    state = json.loads(cache.read_text()) if cache.exists() else {}
    known = set(state.get("tested", []))
    cursors = state.get("channels", {})
    cursors.setdefault("Hy2_F", state.get("channel", 0))
    items = collect()
    checkpoints = {}
    with cf.ThreadPoolExecutor(4) as pool:
        tasks = {
            name: pool.submit(read_channel, name, cursors.get(name, 0))
            for name in CHANNELS
        }
        for name, task in tasks.items():
            latest, lines = task.result()
            keys = set()
            for line in lines:
                try:
                    item = profiles.parse(line)
                except Exception:
                    continue
                keys.add(fingerprint(item))
                items.append(item)
            checkpoints[name] = latest, keys
            print(name, latest, "profiles", len(keys))
    published = {fingerprint(o) for o in include_previous([], ROOT)}
    known.update(published)
    unique = {fingerprint(o): o for o in items}
    pending = [o for k, o in unique.items() if k not in known]
    print("Skipped", len(unique) - len(pending), "New", len(pending))
    if pending:
        rows = test(pending)
        if rows:
            save(rows, ROOT)
        else:
            print("No new verified profiles, keeping subscription")
        known.update(fingerprint(o) for o in probe.L)
    for name, (latest, keys) in checkpoints.items():
        if keys <= known:
            cursors[name] = latest
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(channels=cursors, tested=sorted(known))))
    tmp.replace(cache)


def collect():
    f = Path("index")
    if not download(INDEX, f):
        raise RuntimeError("Index download failed")
    s = f.read_text(encoding="utf8")
    links = source_links(s)
    Path("raw").mkdir()
    print("Sources", len(links))
    with cf.ThreadPoolExecutor(12) as pool:
        count = sum(
            pool.map(
                lambda pair: download(pair[1], Path("raw", str(pair[0]))),
                enumerate(links),
            )
        )
    print("Downloaded", count)
    if count < 0.9 * len(links):
        raise RuntimeError("Coverage below 90%")
    return profiles.extract()


def test(items):
    hosts = set(map(profiles.host, items))
    with cf.ThreadPoolExecutor(30) as pool:
        probe.ips = dict(zip(hosts, pool.map(profiles.resolve, hosts)))
    probe.L = [o for o in items if probe.ips[profiles.host(o)]]
    B = list(range(len(probe.L)))
    random.shuffle(B)
    print("Testing", len(B), "via", probe.interface)
    rounds = []
    for n, size in enumerate([80, 18, 7, 7, 7, 7]):
        r = {}
        for j in range(0, len(B), size):
            r.update(probe.batch(B[j : j + size], n))
            print(
                "Round", n, "tested", len(r), "passed", sum(v > 0 for v in r.values())
            )
        B = [i for i in B if r[i] > 0]
        rounds.append(r)
        if not B:
            return []
    targets = [i for i in B if probe.L[i]["type"] in ("hysteria", "hysteria2")]
    for start in range(0, len(targets), 13):
        group = targets[start : start + 13]
        print("Checking sustained Hysteria downloads", len(group))
        result = probe.batch(group, None, probe.stable_downloads)
        B = [i for i in B if result.get(i, 1) > 0]
    return [(probe.L[i], rounds[0][i], [r[i] for r in rounds[1:]]) for i in B]


def previous(dest):
    file = dest / "sub.txt"
    if not file.exists():
        return []
    return file.read_text(encoding="utf8").splitlines()


def include_previous(items, dest):
    unique = {json.dumps(o, sort_keys=True): o for o in items}
    for line in previous(dest):
        try:
            o = profiles.parse(line)
        except Exception:
            continue
        unique[json.dumps(o, sort_keys=True)] = o
    return list(unique.values())


def save(rows, dest):
    links = []
    report = []
    for o, ping, rates in sorted(rows, key=lambda row: -statistics.mean(row[2])):
        if len(rates) != 5 or min(rates) <= 0 or ping <= 0:
            continue
        mean = statistics.mean(rates)
        label = f"{len(links) + 1:02d}-{o['type']}-{mean:.2f}Mbps"
        uri = profiles.uri(o, label)
        try:
            if profiles.parse(uri) != o:
                continue
        except Exception:
            continue
        links.append(uri)
        report.append(
            [
                label,
                ping,
                *rates,
                round(mean, 3),
                "N/A"
                if o["type"] == "wireguard"
                else "关闭"
                if o["tls"]["insecure"]
                else "开启",
            ]
        )
    if not links:
        raise RuntimeError("No exportable profiles")
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    for row in report:
        row.extend([stamp, "已验证"])
    old = {}
    if (dest / "report.csv").exists():
        with (dest / "report.csv").open(newline="", encoding="utf8") as f:
            old = {r[0]: r for r in list(csv.reader(f))[1:] if r}
    seen = {line.partition("#")[0] for line in links}
    for line in previous(dest):
        body, _, name = line.partition("#")
        if not body or body in seen:
            continue
        seen.add(body)
        label = "Previous-" + name.removeprefix("Previous-")
        links.append(body + "#" + label)
        prior = old.get(name, [name] + [""] * 8)
        report.append(
            [label, *prior[1:9], prior[9] if len(prior) > 9 else "", "未复核"]
        )
    with open("report.csv", "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "配置",
                "请求耗时（毫秒）",
                "Cloudflare 1 Mbps",
                "Google 1 Mbps",
                "Cloudflare 2 Mbps",
                "Google 2 Mbps",
                "Cloudflare 3 Mbps",
                "均速（Mbps）",
                "TLS 证书验证",
                "上次验证",
                "状态",
            ]
        )
        w.writerows(report)
    Path("sub.txt").write_text("\n".join(links) + "\n", encoding="utf8", newline="\n")
    for name in ["report.csv", "sub.txt"]:
        os.replace(name, dest / name)
    print("Saved", len(links))


def publish():
    def git(*args):
        return sp.run(["git", *args], cwd=ROOT, check=True)

    git("add", "--", "sub.txt", "report.csv")
    if sp.run(
        ["git", "diff", "--cached", "--quiet", "--", "sub.txt", "report.csv"], cwd=ROOT
    ).returncode:
        git("commit", "-m", "更新测量记录", "--", "sub.txt", "report.csv")
    git("push", "origin", "main")


if __name__ == "__main__":
    import msvcrt

    lock = open(ROOT / ".run.lock", "a+b")
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    if (
        hashlib.sha256((ROOT / "sing-box.exe").read_bytes()).hexdigest()
        != "3b05bed4dcbfcaf2cea3de786486d8bcc0354582b104a31db67c3a7c27ff9b2c"
    ):
        raise RuntimeError("Check sing-box binary")
    probe.interface, local_ip = network()
    if not probe.interface or not local_ip:
        raise RuntimeError("No active network")
    print(datetime.datetime.now().isoformat())
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        os.chdir(folder)
        try:
            refresh()
        finally:
            os.chdir(ROOT)
    if "--publish" in sys.argv:
        publish()
