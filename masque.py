import random, time, socket, ssl, http.client as http, hashlib, statistics
import json, subprocess as sp, tempfile, concurrent.futures as cf, csv, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = "warp-sni.csv"


OPERATOR_SNI = {"Irancell": "chatgpt.com", "MCI": "grok.com"}


def targets():
    # IPv4 endpoints from a6462886/my-warp-config, dist/warp-masque.yaml.
    # Only use addresses; keep the existing local account and SNI settings.
    shared = ("198.1", "198.2", "199.1", "199.2")
    standard = [
        (v, "162.159." + suffix, p, n)
        for v in (2, 3)
        for suffix in (("198.32", *shared) if v == 2 else shared)
        for p in (1701, 443, 500, 4500, 4443, 8443, 8095)
        for n in OPERATOR_SNI.values()
    ]
    extra_h2 = [(26, 8095), (43, 1701), (169, 4443), (232, 443)]
    return standard + [
        (2, f"162.159.198.{last}", port, name)
        for last, port in extra_h2
        for name in OPERATOR_SNI.values()
    ]


def load_seed(root):
    data = json.loads((root / "private/seed.json").read_text(encoding="utf-8-sig"))[
        "endpoints"
    ][0]
    if data["type"] != "masque":
        raise ValueError("Expected MASQUE seed")
    return dict(
        type="masque",
        address=["172.16.0.2/32"],
        mtu=1280,
        private_key=data["private_key"],
        peer_public_key=data["peer_public_key"],
    )


ctx = ssl.create_default_context()
hosts = ["speed.cloudflare.com", "www.gstatic.com"]


def endpoint(item, sample):
    v, ip, port, name = item
    ep = dict(
        sample,
        server=ip,
        server_port=port,
        http_version=v,
        tls=dict(enabled=True, server_name=name),
        tag="proxy",
    )
    if v == 3:
        ep["disable_version_fallback"] = True
    return ep


def get(port, n, ips):
    k = n % 2
    c = http.HTTPConnection("127.0.0.1", port, timeout=12)
    try:
        t = time.monotonic()
        c.set_tunnel(ips[k], 443)
        c.connect()
        c.sock = ctx.wrap_socket(c.sock, server_hostname=hosts[k])
        c.request(
            "GET",
            ["/__down?bytes=262144", "/webp/gallery/4.jpg"][k],
            headers={"Host": hosts[k], "Accept-Encoding": "identity"},
        )
        r = c.getresponse()
        b = r.read(262145)
        if r.status == 200 and (
            len(b) == 262144
            if not k
            else hashlib.sha256(b).hexdigest()
            == "5c734b26f04c8317c18e0b6c41fc940a97f8ef76ab46576d692b8a05d1de8107"
        ):
            return round(len(b) * 8 / 1e6 / (time.monotonic() - t), 3)
        return "http" + str(r.status)
    except Exception as e:
        return type(e).__name__
    finally:
        c.close()


def batch(items, sample, interface, core):
    ips = [socket.gethostbyname(h) for h in hosts]
    base = random.randint(23000, 44000)
    cfg = dict(log={"level": "error"}, inbounds=[], endpoints=[], route={"rules": []})
    for i, item in enumerate(items):
        tag = "ep" + str(i)
        cfg["inbounds"].append(
            dict(type="http", listen="127.0.0.1", listen_port=base + i, tag="in" + tag)
        )
        cfg["endpoints"].append(
            dict(endpoint(item, sample), tag=tag, bind_interface=interface)
        )
        cfg["route"]["rules"].append(
            dict(inbound=["in" + tag], action="route", outbound=tag)
        )
    with tempfile.TemporaryDirectory() as d:
        f = Path(d, "config.json")
        f.write_text(json.dumps(cfg))
        proc = sp.Popen(
            [str(core), "run", "-c", str(f)], stdout=sp.DEVNULL, stderr=sp.DEVNULL
        )
        try:
            time.sleep(1)
            if proc.poll() is not None:
                raise RuntimeError("core stopped")

            def one(i):
                rates = []
                for n in range(5):
                    rate = get(base + i, n, ips)
                    rates.append(rate)
                    if not isinstance(rate, float):
                        break
                print(items[i], rates, flush=True)
                return rates

            with cf.ThreadPoolExecutor(len(items)) as pool:
                return list(pool.map(one, range(len(items))))
        finally:
            proc.terminate()
            proc.wait()


def verified(rates):
    return len(rates) == 5 and all(
        isinstance(r, (int, float)) and 0 < r < 1e7 for r in rates
    )


def export(root, sample, rows, stamp=None):
    allowed = set(targets())
    current = {
        tuple(item): rates
        for item, rates in rows
        if tuple(item) in allowed and verified(rates)
    }
    if not current:
        raise RuntimeError("No verified MASQUE results. Previous files retained.")
    stamp = stamp or datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    saved = {i: (r, stamp, "已验证") for i, r in current.items()}
    report = root / REPORT
    if report.exists():
        with report.open(newline="", encoding="utf8") as f:
            for row in list(csv.reader(f))[1:]:
                ip, p = row[1].split(":")
                i = (int(row[0]), ip, int(p), row[2])
                rates = list(map(float, row[4:9]))
                if i in allowed and verified(rates):
                    saved.setdefault(i, (rates, row[9], "未复核"))
    ordered = sorted(
        saved, key=lambda i: (i not in current, -statistics.mean(saved[i][0]))
    )
    entries = []
    table = []
    for j, i in enumerate(ordered, 1):
        rates, date, status = saved[i]
        avg = statistics.mean(rates)
        v, ip, port, sni = i
        label = (
            "" if i in current else "Previous-"
        ) + f"{j:02d}-H{v}-{sni.split('.')[0]}-{ip.split('.')[-1]}-{port}-{avg:.2f}Mbps"
        entries.append(dict(endpoint(i, sample), tag=label))
        table.append([v, f"{ip}:{port}", sni, round(avg, 3), *rates, date, status])
    private = root / "private"
    with tempfile.TemporaryDirectory(dir=private) as folder:
        tmp = Path(folder)
        config = tmp / "verified.json"
        config.write_text(json.dumps(dict(endpoints=entries), indent=2))
        sp.run(
            [str(private / "thronebox.exe"), "check", "-c", str(config)],
            check=True,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        with (tmp / REPORT).open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "HTTP 版本",
                    "地址",
                    "SNI",
                    "五次均速（Mbps）",
                    "CF1",
                    "Google1",
                    "CF2",
                    "Google2",
                    "CF3",
                    "上次验证",
                    "状态",
                ]
            )
            w.writerows(table)
        config.replace(private / "verified.json")
        (tmp / REPORT).replace(report)
    print("MASQUE verified", len(current), "retained", len(saved) - len(current))


def run():
    from checker import network

    sample = load_seed(ROOT)
    interface, _ = network()
    if not interface:
        raise RuntimeError("No network interface")
    items = targets()
    results = []
    for j in range(0, len(items), 5):
        group = items[j : j + 5]
        results.extend(
            zip(group, batch(group, sample, interface, ROOT / "private/thronebox.exe"))
        )
    export(ROOT, sample, results)
    import hid_sub

    hid_sub.make(ROOT)


if __name__ == "__main__":
    run()
