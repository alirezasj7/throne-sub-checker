import concurrent.futures as cf
import copy
import hashlib
import http.client as h
import json
import random
import socket
from functools import lru_cache
import ssl
import subprocess as sp
import time
from pathlib import Path

L = []
ips = {}
interface = ""
ctx = ssl.create_default_context()


@lru_cache(maxsize=2)
def target_ip(host):
    return socket.gethostbyname(host)


def fetch(i, n, port):
    host = "speed.cloudflare.com" if n % 2 else "www.gstatic.com"
    path = (
        "/generate_204"
        if not n
        else "/__down?bytes=262144"
        if n % 2
        else "/webp/gallery/4.jpg"
    )
    c = h.HTTPConnection("127.0.0.1", port, timeout=6 if not n else 11)
    try:
        c.set_tunnel(target_ip(host) if L[i]["type"] == "wireguard" else host, 443)
        t = time.monotonic()
        c.connect()
        c.sock = ctx.wrap_socket(c.sock, server_hostname=host)
        c.request("GET", path, headers={"Host": host, "Accept-Encoding": "identity"})
        r = c.getresponse()
        t1 = time.monotonic()
        b = r.read(262145)
        end = time.monotonic()
        if not n:
            return round((end - t) * 1000) if r.status == 204 else 0
        if r.status != 200 or (
            len(b) != 262144
            if n % 2
            else hashlib.sha256(b).hexdigest()
            != "5c734b26f04c8317c18e0b6c41fc940a97f8ef76ab46576d692b8a05d1de8107"
        ):
            return 0
        return round(8 * len(b) / 1e6 / (end - t1), 4)
    except Exception:
        return 0
    finally:
        c.close()


def stable_downloads(i, n, port):
    # Keep the same core running across activity and an idle interval.
    time.sleep((i % 13) * 0.5)
    for step, pause in enumerate((0, 20, 20, 20, 50, 20, 30), 1):
        time.sleep(pause)
        start = time.monotonic()
        if fetch(i, step, port) <= 0 or time.monotonic() - start > 6:
            return 0
    return 1


def batch(B, n, request=None):
    if request is None:
        request = fetch
    base = random.randrange(15000, 43000)
    cfg = dict(
        log=dict(level="error"),
        inbounds=[],
        outbounds=[],
        endpoints=[],
        route=dict(rules=[]),
    )
    for j, i in enumerate(B):
        o = copy.deepcopy(L[i])
        tag = "o" + str(i)
        cfg["inbounds"].append(
            dict(type="http", listen="127.0.0.1", listen_port=base + j, tag="in" + tag)
        )
        o.update(tag=tag, bind_interface=interface)
        if o["type"] == "wireguard":
            a = o["peers"][0]
            a["address"] = ips[a["address"]]
            cfg["endpoints"].append(o)
        else:
            o["server"] = ips[o["server"]]
            cfg["outbounds"].append(o)
        cfg["route"]["rules"].append(
            dict(inbound=["in" + tag], action="route", outbound=tag)
        )
    if not cfg["outbounds"]:
        cfg["outbounds"] = [dict(type="block", tag="deny")]
    Path("current.json").write_text(json.dumps(cfg))
    proc = sp.Popen(
        [str(Path(__file__).with_name("sing-box.exe")), "run", "-c", "current.json"],
        stdout=sp.DEVNULL,
        stderr=sp.STDOUT,
    )
    try:
        time.sleep(0.65)
        if proc.poll() is None:
            with cf.ThreadPoolExecutor(len(B)) as pool:
                return dict(
                    zip(
                        B,
                        pool.map(
                            lambda pair: request(pair[1], n, base + pair[0]),
                            enumerate(B),
                        ),
                    )
                )
    finally:
        proc.terminate()
        proc.wait()

    print("Retrying smaller batch", len(B))
    if len(B) == 1:
        return {B[0]: -1}
    m = len(B) // 2
    return {**batch(B[:m], n, request), **batch(B[m:], n, request)}
