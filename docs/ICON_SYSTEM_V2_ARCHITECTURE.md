# CORRODE icon system v2 — architecture proposal

**Status:** design only. No application code, image assets, gameplay identifiers, card layouts, or release workflow have been changed by this document.

**Baseline:** `d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`  
**Protected reference:** `backup/icons-baseline-2026-12-23`

## 1. What the current implementation does

The current icon path is split across two places:

1. The Android build workflow extracts image files from five root ZIP archives, normalizes names, writes generated `icon_*.webp` resources, then applies selected overrides from committed assets (weapons, harpoon, ammunition, gas mask, armor and diving suit).
2. `MainActivity.kt` contains the runtime `itemIcons` alias map. `itemIconDrawable(id)` tries the mapped name and then the original key using Android drawable resource lookup.

The result is functional, but the source of truth is distributed: the build script has archive names, output aliases and special-case rules, while Kotlin has a separate item-to-icon map. A correct image can therefore depend on several independent naming decisions.

There are also separate image paths that should not be confused with item icons:
- workbench and base-door drawable selection;
- large backpack and other fixed UI artwork;
- event/tile artwork and UI textures;
- combatant/hazmat sprite rendering in `HazmatRigView.kt`.

These are image uses, but they do not all represent inventory item icons and should not be forced into the item-icon catalog.

## 2. Target architecture

Separate the system into four responsibilities:

### A. Source artwork

Keep original source images in explicit, stable locations:
- selected item artwork in `app/src/main/assets/item_icons/`;
- selected armor artwork in `app/src/main/assets/armor_icons/`;
- gas-mask artwork in `app/src/main/assets/gas_mask.png`;
- the existing ZIP archives as source packs until their contents are deliberately migrated.

Source images remain source material. They are not referenced directly by UI cards.

### B. One item-icon catalog

Introduce one canonical catalog describing each game item icon. The catalog should define, per item:
- stable gameplay item key;
- final drawable resource key;
- source strategy (archive-derived image or explicit project artwork);
- exact source file when explicit artwork is selected;
- any permitted fallback candidates;
- whether a missing icon is an expected placeholder or a build error.

The catalog becomes the single source of truth for item-to-icon identity and build-time artwork selection. The current Kotlin alias map and the workflow's overlapping alias/override tables should ultimately be generated from or replaced by this catalog, not maintained independently.

A small, versioned JSON manifest is a suitable shared format because both the Python image-preparation step and Android runtime can read it. Before implementation, validate the schema and decide whether the Android side should load it from assets or consume generated Kotlin constants. Do not introduce two manually maintained copies.

### C. Resolver

Create a dedicated Kotlin icon resolver, separate from `MainActivity.kt`. Its only responsibilities should be:
- accept a stable item key;
- resolve the catalog entry;
- return the corresponding drawable resource;
- apply the declared fallback policy when the resource is absent;
- expose a diagnosable missing/unknown result rather than silently substituting an unrelated image.

The resolver must not decide card dimensions, icon dimensions, padding, text placement, button layout, or screen-specific styling. Those belong to the future card/presentation layer.

Keep a compatibility entry point while migrating existing call sites so that item IDs and gameplay logic do not need to change all at once.

### D. Presentation layer (later card-system work)

A separate presentation profile will eventually control how an already-resolved image is drawn in a particular card role:
- available icon area;
- fit mode and aspect-ratio handling;
- alignment;
- optional clipping or background treatment;
- scaling limits.

This is intentionally not part of the first icon-catalog/resolver implementation. Card geometry must be designed first, and the icon presentation profile must receive the actual available area from the card. No universal hard-coded icon size should be imposed on every card.

## 3. Required behavior and invariants

1. Existing gameplay item IDs remain unchanged.
2. Existing correct artwork remains unchanged during the first migration.
3. The item-to-image mapping is explicit and deterministic.
4. A missing mapping must not silently resolve to a visually unrelated item.
5. The placeholder remains the fallback where the baseline currently uses it, unless a deliberate per-item policy says the missing artwork should fail the build.
6. Special cases such as rocket projectile versus rocket launcher, semi-automatic rifle versus pistol, SMG, harpoon and harpoon arrows must remain distinct.
7. Armor, gas-mask and diving artwork must retain their current selected source files.
8. Non-item artwork (event tiles, UI textures, backpack, base doors, workbench art and character sprites) remains outside the item catalog unless a later, explicit requirement calls for a shared general asset registry.
9. No gameplay, inventory, crafting, combat, storage or release-version behavior changes as part of icon-system work.
10. The protected baseline branch is never used as a development branch.

## 4. Migration sequence

1. Produce a complete item-key/catalog inventory from the baseline.
2. Record the current final drawable key and source artwork for each item.
3. Mark intentional placeholders and unresolved mappings separately from accidental missing resources.
4. Define and validate the catalog schema.
5. Implement catalog-driven asset generation without changing the produced artwork.
6. Implement the Kotlin resolver and a compatibility wrapper.
7. Replace the existing alias map and build-script duplicate mapping only after parity checks pass.
8. Migrate call sites in controlled groups, keeping their current visual dimensions and scale types unchanged.
9. Compare generated drawable names and image hashes against the baseline wherever output should be identical.
10. Build and test a release before beginning any card-specific presentation changes.

## 5. Validation gates

The migration is not complete until all of these checks pass:

- Every known gameplay item key has an explicit catalog decision.
- Every catalog entry resolves to the intended drawable.
- Explicit source files exist and are valid images.
- Generated drawable names match the catalog.
- No normalized-name collision overwrites another source image without an explicit rule.
- Special weapon, projectile, ammunition, armor, gas-mask and diving mappings are checked individually.
- Missing artwork is reported distinctly from a missing item key.
- The baseline placeholder behavior is preserved where intended.
- All existing item-icon call sites compile and continue to use the same item keys.
- A signed Android release build succeeds.
- The protected baseline remains unchanged.

## 6. Explicitly out of scope for this phase

- Rebuilding card layouts or changing card geometry.
- Changing icon sizes, padding, fit modes or placement in existing screens.
- Replacing or redesigning any artwork.
- Renaming gameplay item IDs.
- Changing inventory, crafting, combat or storage logic.
- Refactoring event images, textures, character sprites or unrelated UI artwork.
- Changing release automation beyond the minimum required to consume the catalog.

## 7. Implementation decision to make before coding

The only unresolved architectural choice is how the shared catalog is consumed by Android:

- **Option A — JSON at runtime:** Python build tooling and Android both read the same JSON manifest. This avoids duplicate mappings but introduces runtime parsing and validation.
- **Option B — generated Kotlin catalog:** the JSON manifest remains canonical, while the build step generates a Kotlin catalog and drawable resources from it. Android then uses typed compiled data, while Python remains responsible for image preparation.

Prefer Option B if it can be added without making the build pipeline fragile. In either case, the manifest—not a second handwritten Kotlin map—must remain the canonical source.

No implementation should start until the complete baseline catalog inventory and the selected consumption method are verified.


## 8. Baseline inventory findings (must be resolved before implementation)

The baseline audit identified 76 UI-visible item keys. Its raw result is useful as an inventory, but its `FOUND/MISSING` status is not authoritative because the audit script does not include every explicit build-time source override. In particular, the audit omits the committed selected-artwork paths for harpoon, harpoon arrows, revolver, selected rifle artwork, armor, gas mask and diving suit.

The following are concrete inconsistencies in the current source and must be represented explicitly in the canonical catalog:

- **Semi-automatic rifle / ПЭшка:** the runtime `itemIcons` map currently resolves `semi_rifle` to `pistol_semiauto`. The Android build workflow separately defines the `semi_rifle` build alias as `rifle_semiauto`, and the workflow prepares both `icon_rifle_semiauto.webp` from `rifle.semiauto.png` and `icon_pistol_semiauto.webp` from `pistol.semiauto.png`. This is a real source-of-truth conflict. The intended artwork must be confirmed from the preserved source images before choosing the canonical target. Do not silently pick one during refactoring.
- **SMG:** the runtime map resolves `smg` to `smg`; the build workflow explicitly overwrites `icon_smg.webp` with `smg.2.png`. The audit script instead lists a legacy `smg_mp5` alias. That audit alias is stale and must not be copied into the new catalog.
- **Harpoon and harpoon arrows:** explicit source images are `item_icons/speargun.png` and `item_icons/speargun.spear.png`, and the build workflow installs them as `icon_harpoon.webp` and `icon_ammo_harpoon.webp`. Their audit `MISSING` status is a false positive.
- **Revolver:** `item_icons/pistol.revolver.png` is explicitly installed as `icon_pistol_revolver.webp`. The audit's missing status is a false positive.
- **Rocket:** `item_icons/ammo.rocket.basic.png` is explicitly installed as `icon_ammo_rocket_basic.webp`; the runtime alias maps `rocket` to `ammo_rocket_basic`. Preserve the distinction between the projectile and launcher.
- **Armor:** selected source images are installed by a dedicated workflow step into `icon_armor_cloth`, `icon_armor_roadsign`, `icon_armor_wood` and `icon_armor_metal`. The archive-only audit does not see these explicit outputs.
- **Gas mask and diving suit:** their selected source images are installed by dedicated workflow steps. The archive-only audit does not see those outputs.

The audit also reported `battery` and `knife_bone` as missing. Unlike the explicit overrides above, no selected source mapping for these keys was found in the inspected workflow steps. Treat them as unresolved baseline entries, not as newly introduced problems. The current placeholder behavior must remain until artwork is deliberately assigned.

### Inventory completion rule

Before implementing the catalog, create a 76-key row-by-row inventory with:
- item key and current display name;
- current runtime alias;
- final drawable key actually produced by the workflow;
- exact source archive or explicit asset path;
- current status: confirmed, intentional placeholder, or unresolved;
- any conflict between runtime and build-time mappings.

Do not derive this inventory from the audit's `FOUND/MISSING` flag alone. The source of truth is the combined Kotlin mapping plus every relevant build-workflow transformation.
