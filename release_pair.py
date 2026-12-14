import json, ipaddress, hashlib
from pathlib import Path
import masque


def load_public(root):
    folder = root / "private"
    a = json.loads((folder / "public-device.json").read_text())["masque"]
    key = a["private_key"]
    if not key or any(
        key in (folder / f).read_text()
        for f in ("verified.json", "seed.json", "hiddify.json")
    ):
        raise ValueError("Personal key or invalid device")
    pin = (folder / "release-key.sha256").read_text().strip()
    if hashlib.sha256(key.encode()).hexdigest() != pin:
        raise ValueError("Wrong release account")
    peer = "".join(
        x for x in a["peer_public_key"].splitlines() if not x.startswith("---")
    )
    return dict(
        type="masque",
        private_key=key,
        peer_public_key=peer,
        address=[str(ipaddress.IPv4Address(a["ipv4"])) + "/32"],
        mtu=1280,
    )


def candidates(root):
    rows = json.loads((root / "private/verified.json").read_text())["endpoints"]
    allowed = set(masque.targets())
    return list(
        dict.fromkeys(
            t
            for e in rows
            if (
                t := (
                    e["http_version"],
                    e["server"],
                    e["server_port"],
                    e["tls"]["server_name"],
                )
            )
            in allowed
        )
    )


def measure(root):
    from checker import network

    sample = load_public(root)
    items = candidates(root)
    interface, _ = network()
    if not interface:
        raise RuntimeError("No network")
    results = []
    for j in range(0, len(items), 4):
        group = items[j : j + 4]
        results.extend(
            zip(
                group,
                masque.batch(group, sample, interface, root / "private/thronebox.exe"),
            )
        )
    (root / "private/public-rates.json").write_text(json.dumps(results))
    return results


def export(root, results):
    import statistics, subprocess as sp, tempfile

    seed = load_public(root)
    valid = set(masque.targets())
    good = {
        tuple(t): statistics.mean(s)
        for t, s in results
        if tuple(t) in valid and masque.verified(s)
    }
    if not good:
        raise RuntimeError("No verified public routes")
    items = sorted(good, key=good.get, reverse=True)
    old = root / "throne.json"
    if old.exists():
        for e in json.loads(old.read_text())["endpoints"]:
            t = (
                e["http_version"],
                e["server"],
                e["server_port"],
                e["tls"]["server_name"],
            )
            if t in valid and t not in items:
                items.append(t)
    endpoints = []
    outbounds = []
    for i, t in enumerate(items, 1):
        v, ip, p, sni = t
        tag = (
            "" if t in good else "Previous-"
        ) + f"M{i:02d}-H{v}-{ip.split('.')[-1]}-{p}-{sni.split('.')[0]}"
        ep = dict(masque.endpoint(t, seed), tag=tag)
        endpoints.append(ep)
        addr = f"{ip}:{p}"
        device = dict(
            private_key=seed["private_key"],
            endpoint_public_key=seed["peer_public_key"],
            ipv4=seed["address"][0].split("/")[0],
            endpoint_v4=addr,
            endpoint_h2_v4=addr,
        )
        outbounds.append(
            dict(
                type="masque",
                tag=tag,
                device=device,
                server_name=sni,
                vhttp=f"h{v}",
                mtu=1280,
                scanner=dict(enabled=False),
            )
        )
    with tempfile.TemporaryDirectory(dir=root / "private") as folder:
        d = Path(folder)
        for name, obj in [
            ("throne.json", dict(endpoints=endpoints)),
            ("hiddify.json", dict(outbounds=outbounds)),
        ]:
            (d / name).write_text(json.dumps(obj, indent=2) + "\n", encoding="ascii")

        def run(*args):
            sp.run(args, cwd=d, stdout=sp.DEVNULL, stderr=sp.DEVNULL, check=True)

        run(root / "private/thronebox.exe", "check", "-c", "throne.json")
        h = Path(r"C:\Program Files\Hiddify\HiddifyCore.exe")
        run(h, "parse", "hiddify.json", "-o", "parsed.json")
        run(h, "build", "-c", "parsed.json", "-o", "built.json")
        built = [
            x
            for x in json.loads((d / "built.json").read_text())["outbounds"]
            if x["type"] == "masque"
        ]
        if len(built) != len(items) or any(
            x["device"] != y["device"]
            or x["server_name"] != y["server_name"]
            or x["vhttp"] != y["vhttp"]
            for x, y in zip(built, outbounds)
        ):
            raise RuntimeError("Hiddify mismatch")
        for name in ("throne.json", "hiddify.json"):
            (d / name).replace(root / name)
    print("Verified", len(good), "retained", len(items) - len(good))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    export(root, measure(root))
