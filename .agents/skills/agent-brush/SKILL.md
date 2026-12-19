---
name: agent-brush
description: Image editing toolkit for AI agents. Use for background removal, edge cleanup, compositing, cropping, resizing, format conversion, and validating image assets.
---

# AgentBrush — CORRODE image asset tooling

AgentBrush is a Python image-processing toolkit. It is not an autonomous agent or a hosted editor. Use it as a deterministic command-line/Python tool when preparing image assets for CORRODE.

## Setup

Install the pinned project dependency:

```bash
python -m pip install -r tools/image-processing/requirements.txt
```

Check the installation:

```bash
agentbrush --help
```

## Background removal

Use edge-connected flood fill, not global color thresholding. This preserves same-colored details enclosed by the artwork. AgentBrush is a Python CLI/library; it does not provide a browser editor. The companion browser app is CORRODE Asset Cutter at `tools/image-processing/browser/index.html`.

```bash
agentbrush remove-bg input.png output.png --color "R,G,B" --smooth
```

Replace `R,G,B` with the actual background color sampled from the image border. Do not guess the key color. The CLI examples follow the upstream README; do not add unsupported flags such as `--threshold`.

**Important for checkerboard atlases:** a checkerboard baked into RGB is not transparency. A single-color flood fill may remove only one connected checker tone. Inspect the border and the result; do not raise the threshold blindly because that can eat metallic edges and fine details. If the background contains multiple alternating colors, process and validate the color regions deliberately rather than treating the source as an already-transparent PNG.

## Cleanup and crop

```bash
agentbrush border-cleanup input.png output.png --passes 8
agentbrush crop input.png output.png --padding 3
``

Only run border cleanup when there is a visible fringe. Keep the original source untouched.

## Validate and compare

```bash
agentbrush validate check output.png --width 800 --height 600 --transparent
agentbrush validate compare input.png output.png --max-loss 10
``

Choose dimensions appropriate to the asset; do not use the example dimensions blindly. Compare the output against the original and inspect the alpha channel before delivery.

## Other operations

```bash
agentbrush resize input.png output.png --width 512 --height 512 --fit --pad
agentbrush convert input.png output.webp --quality 92
agentbrush composite background.png foreground.png output.png --position center
``

## CORRODE asset rules

- Never overwrite the only original atlas or source image.
- Preserve the original artwork, pictograms, metallic edges, corners, and proportions.
- Do not invent missing pixels or redraw a texture unless explicitly requested.
- Keep output assets in a separate output directory until visually checked.
- Report actual dimensions, transparency percentage, warnings, and validation results.
- If the output damages edges or leaves background fragments, reject it and revise the processing; do not label it finished.
