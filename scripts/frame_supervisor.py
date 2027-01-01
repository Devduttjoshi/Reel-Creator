#!/usr/bin/env python3
"""Bridge CLI for Reel-Creator's Layered Frame & Movement Supervisor (docs/supervisor.html).

Commands:
  python3 scripts/frame_supervisor.py --check examples/sher_aur_khargosh_frame_spec.json
  python3 scripts/frame_supervisor.py --diff original.json supervised.json
  python3 scripts/frame_supervisor.py --init my_reel/frame_spec.json --title "My Story"
  python3 scripts/frame_supervisor.py --serve --port 8787
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_SPEC = REPO_ROOT / "examples" / "sher_aur_khargosh_frame_spec.json"


def load_spec(path: pathlib.Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def check_spec(spec: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Validate schema and check mandatory Reel Generation Rules."""
    errors: list[str] = []
    warnings: list[str] = []

    meta = spec.get("meta")
    beats = spec.get("beats")
    layers = spec.get("layers")

    if not isinstance(meta, dict):
        errors.append("Missing or invalid 'meta' object.")
        return errors, warnings
    if not isinstance(beats, list) or not beats:
        errors.append("Missing or empty 'beats' list.")
    if not isinstance(layers, list) or not layers:
        errors.append("Missing or empty 'layers' list.")

    duration = float(meta.get("durationSec", 0))
    width = int(meta.get("width", 1080))
    height = int(meta.get("height", 1920))
    safe = meta.get("safeZones", {"topPx": 180, "bottomPx": 340, "rightPx": 140, "leftPx": 60})

    if duration <= 0:
        errors.append("meta.durationSec must be > 0.")

    # Rule 1: First 3 seconds hook check
    has_hook_text = False
    for layer in layers or []:
        if not layer.get("visible", True):
            continue
        if layer.get("kind") in {"text", "caption"}:
            kfs = layer.get("keyframes", [])
            if any(float(k.get("t", 999)) <= 1.0 and float(k.get("opacity", 1)) > 0.2 for k in kfs):
                has_hook_text = True
    if not has_hook_text:
        warnings.append("Rule 1 (First 3s): No visible text/caption hook active in 0.0–1.0s.")

    # Rule 2: Pattern interrupt check (no beat longer than 4.5s without internal motion)
    for beat in beats or []:
        bid = beat.get("id", "?")
        span = float(beat.get("endSec", 0)) - float(beat.get("startSec", 0))
        if span > 4.5:
            warnings.append(f"Rule 2 (Pacing): Beat {bid} lasts {span:.1f}s (> 4.5s); consider a pattern interrupt.")

    # Rule 3: Safe-zone check for text/caption layers
    for layer in layers or []:
        if not layer.get("visible", True):
            continue
        if layer.get("kind") in {"text", "caption"}:
            for kf in layer.get("keyframes", []):
                x = float(kf.get("x", width / 2))
                y = float(kf.get("y", height / 2))
                t = float(kf.get("t", 0))
                if y < safe.get("topPx", 180) or y > height - safe.get("bottomPx", 340):
                    warnings.append(
                        f"Rule 3 (Safe Zone): Layer '{layer.get('id')}' at t={t:.2f}s has y={y:.0f}px outside vertical safe zone [{safe.get('topPx', 180)}..{height - safe.get('bottomPx', 340)}]."
                    )
                if x < safe.get("leftPx", 60) or x > width - safe.get("rightPx", 140):
                    warnings.append(
                        f"Rule 3 (Safe Zone): Layer '{layer.get('id')}' at t={t:.2f}s has x={x:.0f}px near platform UI edge."
                    )

        # Basic keyframe sanity
        kfs = layer.get("keyframes", [])
        if not kfs:
            warnings.append(f"Layer '{layer.get('id')}' has no keyframes.")
        ts = [float(k.get("t", 0)) for k in kfs]
        if ts != sorted(ts):
            errors.append(f"Layer '{layer.get('id')}' keyframes are not sorted by time 't'.")
        if any(t < 0 or t > duration + 0.01 for t in ts):
            warnings.append(f"Layer '{layer.get('id')}' has keyframes outside [0, {duration}]s.")

    # Rule 6: Check outro phrases
    for beat in beats or []:
        narr = str(beat.get("narration", "")).lower()
        for phrase in ("thanks for watching", "so in conclusion", "like and subscribe"):
            if phrase in narr:
                warnings.append(f"Rule 6 (Ending): Beat {beat.get('id')} contains outro phrase '{phrase}'.")

    return errors, warnings


def diff_specs(orig: dict[str, Any], edited: dict[str, Any]) -> list[str]:
    """Produce a concise revision report between original and user-supervised specs."""
    lines: list[str] = []
    lines.append(f"# Frame Supervision Diff — {edited.get('meta', {}).get('title', 'Untitled')}")

    # Beat approvals & notes
    ob = {b["id"]: b for b in orig.get("beats", [])}
    for b in edited.get("beats", []):
        bid = b["id"]
        prev = ob.get(bid, {})
        if b.get("status") != prev.get("status") or b.get("notes") != prev.get("notes") or b.get("narration") != prev.get("narration"):
            lines.append(f"\n## Beat {bid} ({b.get('startSec')}s–{b.get('endSec')}s) [{b.get('status', 'pending').upper()}]")
            if b.get("narration") != prev.get("narration"):
                lines.append(f"- Narration changed: `{b.get('narration')}`")
            for note in b.get("notes", []):
                lines.append(f"- Note @ f{int(note.get('frame', 0)):03d} ({note.get('t', 0):.2f}s): {note.get('text', '')}")

    # Layer diffs
    ol = {l["id"]: l for l in orig.get("layers", [])}
    el = {l["id"]: l for l in edited.get("layers", [])}

    for lid in ol:
        if lid not in el:
            lines.append(f"\n- REMOVED layer `{lid}` ({ol[lid].get('name')})")

    for lid, layer in el.items():
        if lid not in ol:
            lines.append(f"\n- ADDED layer `{lid}` ({layer.get('name')}, kind={layer.get('kind')}, z={layer.get('zIndex')})")
            continue
        prev = ol[lid]
        changes: list[str] = []
        for field in ("name", "zIndex", "visible", "locked", "opacity"):
            if layer.get(field) != prev.get(field):
                changes.append(f"{field}: {prev.get(field)} -> {layer.get(field)}")
        if layer.get("props") != prev.get("props"):
            changes.append("props/text/style modified")
        if layer.get("keyframes") != prev.get("keyframes"):
            changes.append(f"keyframes: {len(prev.get('keyframes', []))} -> {len(layer.get('keyframes', []))} (timing/motion edited)")
        if changes:
            lines.append(f"\n- MODIFIED layer `{lid}` ({layer.get('name')}): " + "; ".join(changes))

    if len(lines) == 1:
        lines.append("\nNo differences detected.")
    return lines


def init_spec(target: pathlib.Path, title: str) -> None:
    spec = load_spec(DEFAULT_SPEC)
    spec["meta"]["title"] = title
    spec["meta"]["slug"] = "".join(c.lower() if c.isalnum() else "_" for c in title).strip("_") or "new_reel"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=2)
    print(f"Wrote starter frame spec to {target}")


def serve_docs(port: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DOCS_DIR))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Frame Supervisor available at http://127.0.0.1:{port}/supervisor.html")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reel-Creator Frame Supervisor CLI bridge")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", type=pathlib.Path, help="Validate a frame_spec.json against schema & Reel Generation Rules")
    group.add_argument("--diff", nargs=2, type=pathlib.Path, metavar=("ORIG", "EDITED"), help="Diff original vs user-supervised frame_spec.json")
    group.add_argument("--init", type=pathlib.Path, help="Write a new starter frame_spec.json")
    group.add_argument("--serve", action="store_true", help="Serve docs/ locally on 127.0.0.1")
    parser.add_argument("--title", default="New Panchatantra Reel", help="Title for --init")
    parser.add_argument("--port", type=int, default=8787, help="Port for --serve")
    args = parser.parse_args(argv)

    if args.check:
        errors, warnings = check_spec(load_spec(args.check))
        for e in errors:
            print(f"[ERROR] {e}")
        for w in warnings:
            print(f"[WARN]  {w}")
        if not errors and not warnings:
            print(f"[OK] {args.check} passed schema and Reel Generation Rules checks.")
        return 1 if errors else 0

    if args.diff:
        report = diff_specs(load_spec(args.diff[0]), load_spec(args.diff[1]))
        print("\n".join(report))
        return 0

    if args.init:
        init_spec(args.init, args.title)
        return 0

    if args.serve:
        serve_docs(args.port)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
