import base64
import hashlib
import yaml
import collections
import ipaddress
import json
import re
import socket
import urllib.parse as p
import urllib.parse as u
from pathlib import Path

C = collections.Counter()


def key(k):
    b = base64.urlsafe_b64decode(k + "===")
    assert len(b) == 32
    return base64.b64encode(b).decode()


def parse(v):
    if isinstance(v, str):
        prefix, sep, suffix = v.partition("@")
        if sep and "?" not in prefix:
            v = (
                prefix[: prefix.index("://") + 3]
                + prefix.split("://", 1)[1].replace("/", "%2F")
                + "@"
                + suffix
            )
        a = p.urlsplit(v.replace("&amp;", "&"))
        t = a.scheme
        d = dict(p.parse_qsl(a.query.replace("+", "%2B")))
        host = a.hostname
        port = a.port or 443
        pw = p.unquote(a.netloc.rpartition("@")[0])
    else:
        d = v
        t = d["type"]
        host = d.get("server")
        port = d.get("server_port") or d.get("port")
        pw = d.get("password")
        if d.get("peers"):
            peer = d["peers"][0]
            host = peer["address"]
            port = peer["port"]
            d = {
                **d,
                "peer_public_key": peer["public_key"],
                "reserved": peer.get("reserved"),
            }
    t = {"hy2": "hysteria2", "wg": "wireguard"}.get(t, t)
    if t not in ("wireguard", "hysteria", "hysteria2", "anytls"):
        raise ValueError()
    host = host.strip("[] ").lower()
    port = int(port)
    if not re.fullmatch(r"[a-z0-9._:-]+", host):
        raise ValueError("Invalid host")
    assert host and 0 < port <= 65535 and len(host) < 255 and not d.get("detour")
    if t == "wireguard":
        k = key(pw or d.get("private-key") or d.get("private_key"))
        pub = key(d.get("publickey") or d.get("public-key") or d.get("peer_public_key"))
        ad = d.get("address") or d.get("local_address") or [d.get("ip"), d.get("ipv6")]
        if type(ad) == str:
            ad = ad.split(",")
        ad = [str(ipaddress.ip_interface(x)) for x in ad if x]
        assert ad
        peer = dict(
            address=host, port=port, public_key=pub, allowed_ips=["0.0.0.0/0", "::/0"]
        )
        r = d.get("reserved")
        if r:
            if type(r) == str:
                r = (
                    list(map(int, r.split(",")))
                    if "," in r
                    else list(base64.b64decode(r + "==="))
                )
            assert len(r) == 3 and all(0 <= i <= 255 for i in r)
            peer["reserved"] = r
        if d.get("pre_shared_key"):
            peer["pre_shared_key"] = key(d["pre_shared_key"])
        return dict(
            type=t,
            address=ad,
            private_key=k,
            peers=[peer],
            mtu=int(d.get("mtu") or 1408),
        )
    tls = d.get("tls") if isinstance(d.get("tls"), dict) else {}
    sni = (
        tls.get("server_name")
        or d.get("sni")
        or d.get("peer")
        or d.get("servername")
        or host
    )
    ins = any(
        str(d.get(i)).lower() in ["true", "1"]
        for i in ["skip-cert-verify", "insecure", "allowInsecure", "allow_insecure"]
    ) or bool(tls.get("insecure"))
    assert not d.get("pinSHA256") and not tls.get("certificate_public_key_sha256")
    tls2 = dict(enabled=True, server_name=str(sni), insecure=ins)
    al = tls.get("alpn") or d.get("alpn")
    if al:
        tls2["alpn"] = al if type(al) == list else al.split(",")
    if tls.get("disable_sni") or str(
        d.get("disable-sni") or d.get("disable_sni")
    ).lower() in ["true", "1"]:
        tls2["disable_sni"] = True
    o = dict(type=t, server=host, server_port=port, tls=tls2)
    if t == "hysteria":
        o.update(
            auth_str=str(
                d.get("auth") or d.get("auth-str") or d.get("auth_str") or pw or ""
            ),
            up_mbps=int(d.get("upmbps") or 10),
            down_mbps=int(d.get("downmbps") or 50),
        )
        if d.get("obfs"):
            o["obfs"] = str(d["obfs"])
    else:
        assert pw
        o.update(password=str(pw))
        ob = d.get("obfs")
        if ob and t == "hysteria2":
            op = ob.get("password") if type(ob) == dict else d.get("obfs-password")
            if op:
                o["obfs"] = dict(type="salamander", password=str(op))
    return o


def host(o):
    return o.get("server") or o["peers"][0]["address"]


def resolve(h):
    try:
        for a in socket.getaddrinfo(h, None, socket.AF_INET):
            ip = ipaddress.ip_address(a[4][0])
            if ip.is_global and not ip.is_multicast:
                return str(ip)
    except Exception:
        pass


def uri(o, label):
    t = o["type"]
    q = {}
    if t == "wireguard":
        peer = o["peers"][0]
        h = peer["address"]
        port = peer["port"]
        pw = o["private_key"]
        q.update(
            publickey=peer["public_key"], address=",".join(o["address"]), mtu=o["mtu"]
        )
        if "reserved" in peer:
            q["reserved"] = ",".join(map(str, peer["reserved"]))
        if "pre_shared_key" in peer:
            q["pre_shared_key"] = peer["pre_shared_key"]
    else:
        h = o["server"]
        port = o["server_port"]
        pw = o.get("password", "")
        tls = o["tls"]
        if tls["insecure"]:
            q["insecure"] = 1
        if tls.get("disable_sni"):
            q["disable_sni"] = "true"
        if tls.get("alpn"):
            q["alpn"] = ",".join(tls["alpn"])
        q["sni"] = tls["server_name"]
        if t == "anytls":
            q["security"] = "tls"
        if t == "hysteria":
            q.update(auth=o["auth_str"], upmbps=o["up_mbps"], downmbps=o["down_mbps"])
        if t == "hysteria" and o.get("obfs"):
            q["obfs"] = o["obfs"]
        elif "obfs" in o:
            q.update({"obfs": "salamander", "obfs-password": o["obfs"]["password"]})
    return (
        t
        + "://"
        + (u.quote(pw, safe="") + "@" if pw else "")
        + h
        + ":"
        + str(port)
        + "?"
        + u.urlencode(q, quote_via=u.quote)
        + "#"
        + label
    )


def emit(x):
    try:
        o = parse(x)
        profiles[json.dumps(o, sort_keys=True)] = o
    except Exception:
        rejected[
            str(x.get("type") if isinstance(x, dict) else x.partition(":")[0])
        ] += 1


seen = set()
pat = re.compile(r'(?i)\b(hysteria2?|hy2|anytls|masque|wireguard|wg|warp)://[^\s"<>]+')
kind = re.compile(r"(?i)\b(?:hysteria2?|hy2|anytls|masque|wireguard|wg|warp)\b")


def walk(z, depth=0):
    if depth > 8:
        return
    if isinstance(z, dict):
        if kind.fullmatch(str(z.get("type", ""))):
            C[z["type"]] += 1
            emit(z)
            return
        for k in [
            "proxies",
            "outbounds",
            "endpoints",
            "configs",
            "servers",
            "proxy-providers",
        ]:
            if k in z:
                walk(z[k], depth + 1)
    elif isinstance(z, list):
        for a in z:
            walk(a, depth + 1)


profiles = {}
rejected = collections.Counter()


def extract():
    seen.clear()
    profiles.clear()
    rejected.clear()
    C.clear()
    for f in Path("raw").iterdir():
        b = f.read_bytes().strip()
        key = hashlib.sha256(b).digest()
        if key in seen:
            continue
        seen.add(key)
        if b"://" not in b[:500] and re.match(rb"^[\w+/=\s-]{30}", b):
            try:
                b = base64.urlsafe_b64decode(b + b"===")
            except Exception:
                pass
        s = b.decode("utf-8-sig", "replace").strip()
        if not kind.search(s):
            continue
        for m in pat.finditer(s):
            x = m.group().split("#")[0]
            C[m[1] + "://"] += 1
            emit(x)
        if re.search(
            r'(?i)\btype["\x27]?\s*:\s*["\x27]?(hysteria2?|hy2|anytls|masque|wireguard|wg|warp)\b',
            s,
        ):
            try:
                s = re.sub(r"(?m)^\s*//.*$", "", s)
                s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", s)
                try:
                    z = json.JSONDecoder().raw_decode(s.strip())[0]
                except Exception:
                    z = yaml.load(
                        s, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)
                    )
                walk(z)
            except Exception as e:
                print(f.name, type(e).__name__, flush=True)
                for line in s.splitlines():
                    if kind.search(line) and line.strip().startswith("- {"):
                        try:
                            walk(
                                yaml.load(
                                    line.strip()[2:],
                                    Loader=getattr(
                                        yaml, "CSafeLoader", yaml.SafeLoader
                                    ),
                                )
                            )
                        except Exception:
                            pass
    print("decoded", len(profiles), "rejected", rejected)
    return list(profiles.values())
