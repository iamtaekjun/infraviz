"""Performance measurement (SPEC §10.5): normalize + analyze time, peak memory, path count,
snapshot size, per synthetic size. Each size runs in its own process so peak memory is clean.

    python tools/perf.py --sizes S M L [--check-x 2] [--json OUT]

--check-x N fails (exit 1) when a measurement exceeds N times its target: CI uses S with 2.
The targets are hypotheses to be corrected by measurement, not established limits.
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_SECONDS = {"S": 5, "M": 30, "L": 180}
TARGET_MB = {"S": 500, "M": 1024, "L": 3072}


def measure_one(size: str, seed: int) -> dict[str, object]:
    sys.path[:0] = [str(ROOT / "cli" / "src"), str(ROOT / "cli" / "tests"), str(ROOT / "tools")]
    from datetime import UTC, datetime

    from gen_synthetic import build
    from infraviz.analyze import analyze
    from infraviz.scan import ScanOptions, run_scan

    b = build(size, seed)
    timings: dict[str, float] = {}
    snap = run_scan(
        b.w.session(),
        ScanOptions(regions=["ap-northeast-2"]),
        clock=lambda: datetime(2026, 1, 1, tzinfo=UTC),
        timings=timings,
    )
    t = time.perf_counter()
    result, notes = analyze(snap)
    timings["analyze"] = time.perf_counter() - t
    text = result.model_dump_json()
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = rss / (1024 * 1024) if sys.platform == "darwin" else rss / 1024
    return {
        "size": size,
        "nodes": len(result.nodes),
        "relationships": len(result.relationships),
        "paths": len(result.paths),
        "findings": len(result.findings),
        "path_limit_hit": any(n.reason == "path_limit" for n in notes),
        "normalize_s": round(timings["normalize"], 2),
        "analyze_s": round(timings["analyze"], 2),
        "normalize_analyze_s": round(timings["normalize"] + timings["analyze"], 2),
        "fake_collect_s": round(timings["collect"], 2),
        "peak_mb": round(peak_mb),
        "snapshot_mb": round(len(text) / 1e6, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", nargs="+", default=["S"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--check-x", type=float, default=None)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--one", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.one:
        print(json.dumps(measure_one(args.one, args.seed)))
        return 0
    results = []
    for size in args.sizes:
        out = subprocess.run(
            [sys.executable, __file__, "--one", size, "--seed", str(args.seed)],
            capture_output=True,
            text=True,
            check=True,
        )
        results.append(json.loads(out.stdout.strip().splitlines()[-1]))
    host = (
        f"{platform.machine()} {platform.processor() or ''} {platform.system()} "
        f"Python {platform.python_version()}".replace("  ", " ")
    )
    failed = []
    for r in results:
        size = str(r["size"])
        print(
            f"{size}: {r['nodes']} nodes, {r['paths']} paths, "
            f"normalize+analyze {r['normalize_analyze_s']}s (target {TARGET_SECONDS[size]}s), "
            f"peak {r['peak_mb']} MB (target {TARGET_MB[size]} MB), "
            f"snapshot {r['snapshot_mb']} MB"
        )
        if args.check_x is not None:
            if float(r["normalize_analyze_s"]) > TARGET_SECONDS[size] * args.check_x:  # type: ignore[arg-type]
                failed.append(f"{size} time")
            if float(r["peak_mb"]) > TARGET_MB[size] * args.check_x:  # type: ignore[arg-type]
                failed.append(f"{size} memory")
    if args.json:
        args.json.write_text(json.dumps({"host": host, "results": results}, indent=2))
    if failed:
        print("regression: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
