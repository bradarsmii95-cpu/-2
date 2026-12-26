#!/usr/bin/env python3
"""Build deterministic square UI icon resources without modifying source artwork."""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CANVAS = 512
CONTENT = 448
SUPPORTED = {".png", ".jpg", ".jpeg", ".webp"}


def source_images() -> list[tuple[str, Path]]:
    result: list[tuple[str, Path]] = []
    for group in ("item_icons", "armor_icons"):
        folder = ROOT / "app/src/main/assets" / group
        if folder.is_dir():
            result.extend((group.removesuffix("_icons"), p) for p in sorted(folder.iterdir())
                          if p.is_file() and p.suffix.lower() in SUPPORTED)
    gas_mask = ROOT / "app/src/main/assets/gas_mask.png"
    if gas_mask.is_file():
        result.append(("armor", gas_mask))
    return result


def prepare(source: Path, target: Path) -> dict[str, object]:
    with Image.open(source) as opened:
        image = opened.convert("RGBA")
    original_size = image.size
    bounds = image.getchannel("A").getbbox()
    if bounds is None:
        raise ValueError(f"Image contains no visible pixels: {source}")
    image = image.crop(bounds)
    image.thumbnail((CONTENT, CONTENT), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    offset = ((CANVAS - image.width) // 2, (CANVAS - image.height) // 2)
    canvas.alpha_composite(image, offset)
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target, "WEBP", quality=92, method=6)

    return {
        "source": source.relative_to(ROOT).as_posix(),
        "source_size": list(original_size),
        "visible_bounds": list(bounds),
        "output": target.relative_to(ROOT).as_posix(),
        "output_size": [CANVAS, CANVAS],
        "content_box": [offset[0], offset[1], offset[0] + image.width, offset[1] + image.height],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output_root = args.output.resolve()
    if output_root.exists():
        shutil.rmtree(output_root)
    drawable = output_root / "res/drawable-nodpi"
    records = []
    used_names: set[str] = set()

    for group, source in source_images():
        safe_stem = re.sub(r"[^a-z0-9_]+", "_", source.stem.lower()).strip("_")
        name = f"corrode_prepared_{group}_{safe_stem}.webp"
        if name in used_names:
            raise SystemExit(f"Duplicate normalized resource name: {name}")
        used_names.add(name)
        records.append(prepare(source, drawable / name))

    if not records:
        raise SystemExit("No source UI icons found; refusing to create an empty prepared resource set.")

    manifest = {
        "schema": 1,
        "canvas": [CANVAS, CANVAS],
        "content_limit": [CONTENT, CONTENT],
        "format": "WEBP",
        "resources": records,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "corrode_ui_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Prepared {len(records)} CORRODE UI images on {CANVAS}x{CANVAS} transparent canvases.")
    print(f"Generated resources: {drawable}")


if __name__ == "__main__":
    main()
