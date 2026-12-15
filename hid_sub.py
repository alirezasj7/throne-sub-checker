import json, ipaddress
from masque import OPERATOR_SNI
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def make(root=ROOT):
    folder = root / "private"
    rows = json.loads((folder / "verified.json").read_text())["endpoints"]
    public = []
    private = []
    for i, e in enumerate(rows, 1):
        ip = str(ipaddress.IPv4Address(e["server"]))
        port = int(e["server_port"])
        sni = e["tls"]["server_name"]
        v = int(e["http_version"])
        if (
            sni not in OPERATOR_SNI.values()
            or v not in (2, 3)
            or not 0 < port < 65536
        ):
            raise ValueError("Unexpected endpoint")
        tag = (
            "Previous-" if e["tag"].startswith("Previous-") else ""
        ) + f"M{i:02d}-H{v}-{ip.split('.')[-1]}-{port}-{sni.split('.')[0]}"
        public.append(
            f"warp://auto?mode=masque&masque_sni={sni}&vhttp=h{v}&scan=true&scan_cidrs={ip}/32&scan_ports={port}#{tag}"
        )
        addr = f"{ip}:{port}"
        device = dict(
            private_key=e["private_key"],
            endpoint_public_key=e["peer_public_key"],
            ipv4=e["address"][0].split("/")[0],
            endpoint_v4=addr,
            endpoint_h2_v4=addr,
        )
        private.append(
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
    if not public:
        raise ValueError("Empty")
    tmp = folder / "hiddify.tmp"
    tmp.write_text(json.dumps(dict(outbounds=private), indent=2))
    tmp.replace(folder / "hiddify.json")
    (root / "hiddify.txt").write_text(
        "\n".join(public) + "\n", encoding="ascii", newline="\n"
    )


if __name__ == "__main__":
    make()
