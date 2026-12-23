# CORRODE icon system — baseline snapshot

**Purpose:** preserve the complete pre-refactor state of the current icon/image pipeline so the original implementation can be restored or compared during card-system work.

## Immutable source baseline

- Repository: `bradarsmii95-cpu/-2`
- Original working branch: `push-infrastructure`
- Original baseline commit: `d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`
- Baseline date: 2026-12-23
- Backup branch: `backup/icons-baseline-2026-12-23`

The backup branch was created directly from the baseline commit. All tracked project files, resources, source archives, Kotlin code and workflow definitions are therefore preserved at that exact revision. This document is the only addition on top of the baseline commit; no application source, assets, mappings or build logic were changed.

## Runtime icon lookup

The main item-icon lookup is in:

- `app/src/main/java/ru/oxide/offline/MainActivity.kt`
  - `itemIcons` mapping: approximately lines 2449–2473.
  - `itemIconDrawable(id)`: approximately lines 2842–2847.
  - Lookup order: mapped alias first, then original item key.
  - Resource lookup: `resources.getIdentifier("icon_" + candidate, "drawable", packageName)`.
  - If no resource is found, the lookup returns `0`; call sites generally use `R.drawable.ic_item_placeholder`.

Other specialized lookup paths in `MainActivity.kt` include:

- `workbenchIconDrawable(level)` — workbench icon aliases.
- `baseDoorIconDrawable()` — base-tier door icon.
- `baseStatRow(..., iconName, ...)` — direct drawable-name lookup.
- Several UI surfaces use `itemIconDrawable` directly, including menu, inventory/backpack, storage, crafting, action, loot/result and resource-transfer views.
- A number of ImageViews specify their own dimensions and scale type locally. Most item views use `FIT_CENTER`; some non-item tiles and event artwork use other settings such as `CENTER_CROP`.

Related files:

- `app/src/main/java/ru/oxide/offline/BackpackCatalog.kt` — gameplay item classification and equipment catalog; it is not the visual icon registry.
- `app/src/main/java/ru/oxide/offline/HazmatRigView.kt` — separate character-sprite renderer for combatants, using drawable resources and bitmap fitting. It is not the item-icon lookup.
- `app/src/main/res/drawable/ic_item_placeholder.xml` — fallback item image.
- `app/src/main/res/drawable/icon_largebackpack.xml` — dedicated backpack image resource.

## Build-time icon pipeline

The main build-time implementation is in:

- `.github/workflows/android.yml`

The workflow creates Android drawable resources during the build; many generated `icon_*.webp` files are not stored as committed drawable files. The workflow:

1. Reads five ZIP archives from the repository root:
   - `Айтемы.zip`
   - `Компоненты.zip`
   - `Ресурсы.zip`
   - `объекты ,структуры.zip`
   - `шмот.zip`
2. Extracts image files, normalizes their names and writes generated `icon_*.webp` resources into `app/src/main/res/drawable-nodpi`.
3. Applies explicit selected artwork from `app/src/main/assets/item_icons` for the semi-automatic rifle, revolver, rocket projectile, SMG, harpoon and harpoon arrows.
4. Creates selected item aliases and applies special candidate rules for rocket, arrow and ammunition images.
5. Applies the gas-mask artwork from `app/src/main/assets/gas_mask.png`.
6. Applies selected armor artwork from `app/src/main/assets/armor_icons`.
7. Applies diving-suit artwork from `app/src/main/assets/item_icons/diving.wetsuit.png`.
8. Continues with the separate hazmat character-art processing pipeline.

The workflow explicitly states that it reads committed source artwork and does not read the `icon-inbox` branch. The root `icon-inbox/` directory is present in the baseline tree, but it is not a source input to this build step.

## Committed source artwork

The baseline includes these source-art groups:

- `app/src/main/assets/item_icons/`
  - `ammo.rocket.basic.png`
  - `diving.wetsuit.png`
  - `pistol.revolver.png`
  - `pistol.semiauto.png`
  - `rifle.semiauto.png`
  - `smg.2.png`
  - `speargun.png`
  - `speargun.spear.png`
- `app/src/main/assets/armor_icons/`
  - `burlap.headwrap.png`
  - `coffeecan.helmet.png`
  - `heavy.plate.helmet.png`
  - `metal.facemask.png`
  - `wood.armor.helmet.png`
- `app/src/main/assets/gas_mask.png`

The baseline also preserves all five ZIP source archives listed above, all Android drawable and drawable-nodpi resources, the launcher image, combatant artwork, hazmat artwork, and the complete Kotlin source tree.

## Icon audit workflow

- Workflow: `.github/workflows/audit-icons.yml`
- It reads the five ZIP archives and the item/category/name/icon maps from `MainActivity.kt`.
- It creates a complete archive manifest, normalized image-stem list, item-to-icon mapping report, contact sheets, duplicate-name report and invalid-image report.
- Its output is uploaded as the `corrode-item-icon-audit` artifact.

Baseline audit execution:
- Workflow run: #258
- Run ID: `51319136405`
- Result: **success**
- Artifact ID: `17656613012`
- Artifact SHA-256: `2d7158dafdfa371225b0aa1079908d7ea6a088ca2a8e6ee7bfa2cef009fcd8dd`
- Artifact retention expires: 2026-12-30

## Baseline build verification

The baseline commit was built successfully before any icon-system refactor:

- Android build workflow run: #555
- Run ID: `51319136340`
- Commit: `d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`
- Result: **success**
- The build's icon installation, selected item-artwork, gas-mask, armor and diving-artwork steps all completed successfully.
- Release APK artifact: `corrode-release-apk`
- APK artifact size: 46,532,588 bytes
- APK artifact SHA-256: `a111617a147455a4cf92603937db80785d6840bdacc8093198297ccaad5824e7`

This confirms that the preserved baseline was a successfully built release revision. It does not claim that every possible icon key has artwork; the existing placeholder and candidate-fallback behavior is part of the preserved baseline.

## Restoration guidance

- To inspect or recover the exact pre-refactor application state, use commit `d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`.
- To compare future work against the preserved baseline, compare the working branch with `backup/icons-baseline-2026-12-23`.
- For a selective rollback, restore only the relevant baseline files together with their required source assets and workflow steps. Restoring only `MainActivity.kt` is not sufficient if the build-time icon-generation workflow or its input archives have also changed.
- Do not develop new icon/card behavior on this backup branch. Keep it as the protected reference snapshot.


## Baseline audit findings and limits

The successful audit run reported:

- 99 archive entries / images inspected.
- 76 item keys checked.
- 15 entries marked `MISSING`.
- 0 normalized-name collisions.
- 0 invalid images.

Important: the audit's matching logic is not a complete model of the Android build pipeline. It checks archive filename matches and already-committed `icon_*` drawables, but does not fully account for every explicit source-art conversion and alias step in `android.yml`. Therefore some `MISSING` labels are false positives for the final build output. Examples include the explicitly applied harpoon, harpoon-arrow, armor, diving and selected weapon images. The successful baseline build confirms that the dedicated conversion steps completed; it does not independently prove every item key has a unique visible image.

The audit also marked `battery` and `knife_bone` as missing in its baseline mapping. These are recorded as pre-existing audit findings only. They were not changed as part of the backup work and must not be silently treated as newly introduced regressions during later refactoring.

