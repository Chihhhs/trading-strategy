#!/usr/bin/env python3
"""Build a 20-coin disjoint Hyperliquid 4h dataset for edge/alpha research.

Combines the original 10-coin fixture with the unseen 10-coin collection
(zero overlap) into a single point-in-time dataset. Validates common
timestamps, no gaps, funding coverage, and active metadata before output.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INTERVAL_MS = 4 * 60 * 60 * 1000


def load_fixture(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_combined(
    original_path: Path,
    unseen_path: Path,
    original_funding_manifest: Path,
    unseen_funding_manifest: Path,
    meta_path: Path,
) -> dict:
    original = load_fixture(original_path)
    unseen = load_fixture(unseen_path)

    orig_coins = set(k.upper() for k in original["data"])
    unseen_coins = set(k.upper() for k in unseen["data"])
    overlap = orig_coins & unseen_coins
    if overlap:
        raise ValueError(f"universe overlap detected: {sorted(overlap)}")

    # Align both fixtures to their intersection of timestamps.
    def _timestamps(fixture):
        sets = []
        for coin, bars in fixture["data"].items():
            sets.append({int(b["time"]) for b in bars})
        return sorted(set.intersection(*sets))

    ts_a = _timestamps(original)
    ts_b = _timestamps(unseen)
    common = sorted(set(ts_a) & set(ts_b))

    combined_data = {}
    for source in (original, unseen):
        for coin, bars in source["data"].items():
            key = coin.upper()
            by_time = {int(b["time"]): b for b in bars}
            aligned = [by_time[t] for t in common if t in by_time]
            if len(aligned) != len(common):
                raise ValueError(f"coin {key} missing {len(common)-len(aligned)} common bars")
            combined_data[key] = aligned

    coins = sorted(combined_data)
    # Verify no gaps.
    for coin, bars in combined_data.items():
        times = [int(b["time"]) for b in bars]
        gaps = {b - a for a, b in zip(times, times[1:])}
        bad = gaps - {INTERVAL_MS}
        if bad:
            raise ValueError(f"coin {coin} has non-standard gaps: {bad}")

    # Verify funding coverage for each coin.
    all_funding = {}
    for manifest_path in (original_funding_manifest, unseen_funding_manifest):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        data_dir = Path(manifest["data_directory"].replace("\\", "/"))
        if not data_dir.is_dir():
            data_dir = manifest_path.parent / data_dir.name
        for coin in manifest["completed_coins"]:
            rows = json.loads((data_dir / f"{coin}.json").read_text(encoding="utf-8"))
            all_funding[coin.upper()] = rows

    funding_gaps = {}
    last_ts = max(common)
    for coin in coins:
        rows = all_funding.get(coin, [])
        if not rows:
            funding_gaps[coin] = "missing"
            continue
        latest = max(int(r["time"]) for r in rows)
        if latest < last_ts - INTERVAL_MS:
            funding_gaps[coin] = f"stale_by_{last_ts - latest}ms"
    if any(v != "ok" for v in funding_gaps.values()):
        pass  # Non-fatal; report in QA.

    # Verify metadata completeness.
    meta = load_fixture(meta_path)
    assets = meta.get("assets", {})
    # Hyperliquid uses mixed-case names like kBONK / kPEPE; match case-insensitively.
    assets_upper = {k.upper(): v for k, v in assets.items()}
    missing_meta = [c for c in coins if c not in assets_upper or "sz_decimals" not in assets_upper[c]]
    delisted = [
        c for c in coins
        if c in assets_upper and assets_upper[c].get("is_delisted", False)
    ]

    qa_checks = {
        "exactly_20_coins": len(coins) == 20,
        "zero_overlap": not bool(overlap),
        "common_timestamps": len(common) >= 4000,
        "no_non_standard_gaps": True,
        "funding_all_present": not any(v == "missing" for v in funding_gaps.values()),
        "funding_through_final_bar": not any("stale" in str(v) for v in funding_gaps.values()),
        "metadata_complete": not missing_meta,
        "all_active": not delisted,
    }

    fixture = {
        "schema_version": 1,
        "research_id": "edge_alpha_discovery_20coin_4h",
        "execution_authorized": False,
        "interval": "4h",
        "generated_at": max(
            original.get("generated_at", ""),
            unseen.get("generated_at", ""),
        ),
        "data": combined_data,
    }

    qa_report = {
        "research_id": "edge_alpha_discovery_20coin_4h",
        "execution_authorized": False,
        "qa_status": "PASS" if all(qa_checks.values()) else "FAIL",
        "checks": qa_checks,
        "coins": coins,
        "common_bars": len(common),
        "bars_per_coin": {c: len(bars) for c, bars in combined_data.items()},
        "funding_status": funding_gaps if funding_gaps else "all_ok",
        "metadata_missing": missing_meta,
        "delisted": delisted,
        "blockers": [k for k, v in qa_checks.items() if not v],
    }
    return fixture, qa_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-fixture", type=Path,
                       default=ROOT / "data/clean_room/hyperliquid_4h_current.json")
    parser.add_argument("--unseen-fixture", type=Path,
                       default=ROOT / "data/clean_room/cross_sectional_momentum_unseen_4h.json")
    parser.add_argument("--original-funding", type=Path,
                       default=ROOT / "data/clean_room/hyperliquid_4h_funding.json")
    parser.add_argument("--unseen-funding", type=Path,
                       default=ROOT / "data/clean_room/cross_sectional_momentum_unseen_4h_funding.json")
    parser.add_argument("--meta", type=Path,
                       default=ROOT / "data/clean_room/hyperliquid_meta_current.json")
    parser.add_argument("--output-fixture", type=Path,
                       default=ROOT / "data/clean_room/edge_alpha_20coin_4h.json")
    parser.add_argument("--output-qa", type=Path,
                       default=ROOT / "data/research_artifacts/edge_alpha_dataset_qa.json")
    args = parser.parse_args()

    fixture, qa = build_combined(
        args.original_fixture, args.unseen_fixture,
        args.original_funding, args.unseen_funding, args.meta,
    )
    args.output_fixture.parent.mkdir(parents=True, exist_ok=True)
    args.output_fixture.write_text(json.dumps(fixture, indent=2), encoding="utf-8")
    args.output_qa.parent.mkdir(parents=True, exist_ok=True)
    args.output_qa.write_text(json.dumps(qa, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"fixture": str(args.output_fixture),
                      "coins": len(qa["coins"]),
                      "common_bars": qa["common_bars"],
                      "qa_status": qa["qa_status"],
                      "blockers": qa["blockers"]}, indent=2))
    if qa["qa_status"] != "PASS":
        raise SystemExit("QA failed; dataset is not ready for frozen replay.")


if __name__ == "__main__":
    main()
