"""Synthetic accounts for performance measurement (SPEC §10.5).

    python tools/gen_synthetic.py --size S|M|L --seed N --mode raw|snapshot --out PATH

- raw: the fake-AWS API data (input for timing normalize + analyze)
- snapshot: scanned + analyzed snapshot (input for viewer timing)

Distribution per VPC: 3 AZs, 6 subnets (3 public, 3 private), NAT, IGW, an ALB with a random
number of listener rules, security groups with a random number of rules, instances with 1-3
ENIs. Everything comes from `random.Random(seed)`, so a size and seed always give the same data.
Uses the test-suite world builder (cli/tests/worlds.py) to stay in step with the collectors.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "cli" / "src"), str(ROOT / "cli" / "tests")]

from worlds import B, ingress, route  # noqa: E402

SIZES = {"S": 1_000, "M": 5_000, "L": 20_000}
FIXED_PER_VPC = 20  # vpc, 3 AZs, 6 subnets, IGW, NAT, 2 RTs, NACL, 3 SGs, ALB, TG
NODES_PER_INSTANCE = 3  # instance + 2 ENIs on average


def build(size: str, seed: int) -> B:
    target = SIZES[size]
    rng = random.Random(seed)
    vpcs = max(1, target // 150)
    per_vpc = max(1, (target // vpcs - FIXED_PER_VPC) // NODES_PER_INSTANCE)
    b = B()
    for v in range(vpcs):
        _vpc(b, rng, v, per_vpc)
    return b


def _vpc(b: B, rng: random.Random, v: int, instances: int) -> None:
    vpc = f"vpc-{v:04x}"
    octet = v % 250
    b.vpc(vpc, f"10.{octet}.0.0/16", name=f"vpc-{v}")
    public, private = [], []
    for i, az in enumerate("abc"):
        pub, priv = f"subnet-{v:04x}p{az}", f"subnet-{v:04x}q{az}"
        b.subnet(pub, vpc, az, f"10.{octet}.{i}.0/24", name=f"pub-{v}-{az}", public_ip=True)
        b.subnet(priv, vpc, az, f"10.{octet}.{10 + i}.0/24", name=f"priv-{v}-{az}")
        public.append(pub)
        private.append(priv)
    igw, nat = f"igw-{v:04x}", f"nat-{v:04x}"
    b.igw(igw, vpc)
    b.nat(nat, public[0], public_ip=f"198.51.{v // 250}.{v % 250}", private_ip=f"10.{octet}.0.5")
    b.rt(f"rtb-{v:04x}p", [route("0.0.0.0/0", GatewayId=igw)], public, vpc=vpc)
    b.rt(f"rtb-{v:04x}m", [route("0.0.0.0/0", NatGatewayId=nat)], vpc=vpc, main=True)
    b.nacl(f"acl-{v:04x}", public + private, vpc=vpc, default=True)
    web, app, db = f"sg-{v:04x}w", f"sg-{v:04x}a", f"sg-{v:04x}d"
    web_rules = [ingress("tcp", 443, 443, "0.0.0.0/0")]
    for _ in range(rng.randint(0, 6)):
        port = rng.choice([22, 80, 8080, 8443, 3389, 9000])
        web_rules.append(ingress("tcp", port, port, rng.choice(["0.0.0.0/0", "203.0.113.0/24"])))
    b.sg(web, web_rules, vpc=vpc)
    b.sg(app, [ingress("tcp", 8080, 8080, web)], vpc=vpc)
    b.sg(db, [ingress("tcp", 5432, 5432, app)], vpc=vpc)

    names = []
    for i in range(instances):
        iid = f"i-{v:04x}{i:04x}"
        in_public = rng.random() < 0.3
        primary = rng.choice(public if in_public else private)
        enis = [
            (
                f"eni-{v:04x}{i:04x}0",
                primary,
                _ip(octet, primary, i, 0),
                [web if in_public else app],
            )
        ]
        for k in range(1, rng.randint(1, 3)):
            subnet = rng.choice(private)
            enis.append((f"eni-{v:04x}{i:04x}{k}", subnet, _ip(octet, subnet, i, k), [app]))
        kw: dict[str, Any] = {}
        if in_public and rng.random() < 0.5:
            kw["public_ip"] = f"203.0.{(v * 7 + i) % 250}.{i % 250 + 1}"
        b.instance(iid, enis, name=f"web-{v}-{i}", **kw)
        names.append(iid)

    targets = [{"Id": iid, "Port": 8080} for iid in rng.sample(names, min(4, len(names)))]
    tg = b.tg(f"tg-{v}", port=8080, vpc=vpc, targets=targets)
    lb = b.lb(f"alb-{v}", public, [web], vpc=vpc)
    rules = [
        {
            "RuleArn": f"rule/{v}/{r}",
            "Priority": str(10 + r),
            "Conditions": [{"Field": "path-pattern", "Values": [f"/svc{r}/*"]}],
            "Actions": [{"Type": "forward", "Order": 1, "TargetGroupArn": tg}],
        }
        for r in range(rng.randint(0, 5))
    ]
    b.listener(lb, 443, "HTTPS", tg, rules=rules)


def _ip(octet: int, subnet: str, i: int, k: int) -> str:
    third = {"p": 0, "q": 10}[subnet[-2]] + "abc".index(subnet[-1])
    return f"10.{octet}.{third}.{(i * 3 + k) % 250 + 4}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", choices=sorted(SIZES), required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", choices=["raw", "snapshot"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    b = build(args.size, args.seed)
    if args.mode == "raw":
        data = {"|".join(str(x) for x in k): v for k, v in b.w.data.items()}
        keyed = {"|".join(str(x) for x in k): v for k, v in b.w.keyed.items()}
        args.out.write_text(json.dumps({"data": data, "keyed": keyed}))
    else:
        from infraviz.analyze import analyze

        snap, _ = analyze(b.scan())
        args.out.write_text(snap.model_dump_json())
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
