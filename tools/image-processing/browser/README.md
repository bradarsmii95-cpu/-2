# CORRODE Asset Cutter

A small browser-based helper for cleaning and extracting UI textures from sprite atlases.

## Open

After GitHub Pages is enabled for this repository with **Build and deployment → Source: GitHub Actions**, the page is published at:

https://bradarsmii95-cpu.github.io/-2/

## Use

1. Open the page in a browser and load the original atlas PNG.
2. Run **Убрать фон с краёв**. The app samples colors from the outer border and removes only connected background pixels.
3. For enclosed checkerboard pockets, enable **Кликнуть по фрагменту фона** and tap the unwanted area.
4. Drag a rectangle around a single texture, give it a name, and add it to the extraction list.
5. Download each extracted PNG separately, or download the cleaned atlas.

All processing is performed locally in the browser. The source file is not uploaded and is never overwritten. Always inspect the extracted PNGs at full size before using them in the game.

## About AgentBrush

The upstream AgentBrush package is a Python CLI/library, not a browser editor. It remains available separately through `tools/image-processing/requirements.txt`. This page is the browser companion for manual atlas cleanup and extraction.
