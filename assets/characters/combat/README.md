# CORRODE — Combat character source references

Original character source images staged for the combat animation pipeline.

- `combatant_01_side.png` — source image 1
- `combatant_02_side.png` — source image 2

## Preparation notes

These are full-body side-view reference images. Preserve both originals unchanged.
They are not yet animation-ready cutouts: the visible backdrop must be removed and
the character silhouettes separated into articulated layers before skeletal motion
can be built.

Planned rig layers per character:
- torso / pelvis
- head and neck
- upper and lower arms, hands
- upper and lower legs, feet
- backpack as a separate rear layer where the silhouette allows it

Keep a shared canvas, consistent ground baseline, and matching character scale.
Do not invent missing body parts or repaint clothing details during extraction.
