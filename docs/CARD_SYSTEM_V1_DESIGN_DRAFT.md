# CORRODE — centralized card presentation system (draft)

**Status:** implementation pass 2. Adds shared linear and frame-based card shells and applies them across menu, inventory, information, action, section, activity/art, event, crafting, furnace, and storage-transfer cards. Gameplay behavior, item identifiers, artwork, inventory data, and release workflow remain unchanged.

**Base:** `push-infrastructure` at `a26bd7322fe0b4b0fcecc59591027863f241bcfc`

## 1. Purpose

Create one reusable visual card system for CORRODE. The system owns the presentation of cards across the game, including inventory cards, while allowing each card role to declare its own layout profile.

This is a presentation refactor, not a gameplay or item-catalog refactor. The same item must keep the same gameplay ID, icon mapping, quantity, actions, and behavior after migration.

The system should eliminate duplicated hand-built card styling without forcing every card into one identical size or content arrangement.

## 2. Visual language to preserve

The following existing CORRODE visual decisions remain the baseline:

- Main cards use a dark, subdued card surface and the established dark card texture.
- Buttons retain their separate, lighter tile texture; do not apply the button texture indiscriminately to card bodies.
- Card edges use a clear dark/black outline or border treatment.
- Orange is the selected/active accent, not a universal decoration.
- Item artwork stays visually distinct from the card surface; do not bake icons into card backgrounds.
- Typography continues to use the project's centralized typography roles: USSR for primary/emphasized labels, Sofia Sans Extra Condensed for descriptions, and Luculent for technical/readout text.
- Preserve the gritty CORRODE / post-apocalyptic interface identity. Avoid generic bright dashboard styling.

A card's selected state, disabled state, rarity/category tint, or warning state must be explicit state styling—not a different ad-hoc card implementation.

## 3. Card roles

The shared system should support named presentation roles rather than a single fixed card template.

| Role | Typical use | Content/layout characteristics |
|---|---|---|
| Section card | Large grouped content panels | Header, optional subtitle, flexible body |
| Navigation tile | Menu and base navigation | Icon/artwork, title, optional short detail |
| Inventory item card | Backpack and item grids | Item icon, item name, quantity/stack information; compact and repeatable |
| Information tile | Read-only item or status summaries | Icon, title, concise detail; no implied click action |
| Action card | Crafting, claim, or contextual actions | Icon, title, detail, clearly separated action control |
| Activity/art card | Farm, event, raid, or location tiles | Background artwork, overlay/caption, optional status/timer/action badges |
| Status card | Health, workbench, base status, timers | Compact structured values with strong information hierarchy |

These roles share the same base visual tokens and state handling. Their content composition remains role-specific.

## 4. Inventory and grid rules

Inventory is part of this card system; it is not a separate visual island.

- Use the established five-card-per-row target for inventory and base item grids.
- Cards in one grid row share equal width and consistent outer spacing.
- Keep item artwork centered in a predictable icon area with `FIT_CENTER` behavior unless a later, explicit artwork profile requires otherwise.
- The item name sits below the icon and may wrap to two lines without changing neighboring card widths.
- Quantity/stack count must have a stable, legible position and must not collide with the icon or title.
- Compact inventory cards should prioritize icon + item name + quantity. Do not squeeze long descriptions into every inventory cell.
- Detailed item information belongs in a separate expanded/detail presentation, not by making all grid cards taller.
- Empty grid slots, if required for alignment, must not look like real selectable items.
- Grid column count is a layout property supplied by the screen/profile; do not hard-code it inside the card component.

The five-column rule applies to inventory/base item grids. It does not force farm/activity tiles, navigation menus, or wide section cards into five columns.

## 5. Layout and sizing contract

The card component must receive its available bounds from the parent layout. It must not guess screen width or impose one universal icon/card size.

Each role/profile may declare:
- preferred aspect ratio or minimum/maximum height;
- internal padding and spacing;
- icon-area bounds and fit mode;
- title/detail line limits and alignment;
- optional badge/quantity/action slots;
- clickability and accessibility description.

Parent screens own:
- number of columns;
- row arrangement;
- outer margins and inter-card spacing;
- full-width versus weighted placement;
- scroll behavior.

The card owns:
- its internal content arrangement;
- visual surface, border, corner treatment and state;
- consistent typography-role application;
- optional icon/badge/action placement within its bounds.

Use dp for geometry and sp for text. Avoid hard-coded screen-pixel assumptions. Text must remain readable on narrow phone layouts.

## 6. Proposed component architecture

Keep this as a small presentation layer, separate from gameplay and asset identity.

Suggested responsibilities:

1. **CardStyle / CardTokens** — shared colors, border widths, corner radii, surface/texture choices, selected/disabled/warning state tokens.
2. **CardProfile** — named role configuration (section, navigation, inventory item, information, action, activity, status).
3. **CorrodeCard / CorrodeCardFrame** — reusable linear and frame-based containers applying shared surfaces and padding while allowing role-specific content composition.
4. **CardContent** — role-specific composition, such as icon/title/quantity or artwork/caption/timer.
5. **GridLayout helper** — parent-side row/column arrangement; accepts the column count and does not own item semantics.

The implementation may use Kotlin data classes and small view-building helpers consistent with the existing Android codebase. Do not introduce a heavy UI framework solely for this refactor.

## 7. Existing code observed on the base branch

The current `MainActivity.kt` contains several independent presentation builders:

- `card()` — section/container card with optional subtitle and textured surface.
- `addFarmTile()` — square artwork tile with caption, optional timer, claim button, and info affordance.
- `addWorkbenchMenuTile()`, `addMenuTile()`, and `addImageMenuTile()` — related navigation tiles with repeated icon/title/detail construction.
- `addCompactBagTile()` and `addBagGrid()` — compact backpack item cards and row construction.
- `addInfoTile()` — read-only icon/title/detail tile.
- `addActionTile()` — icon/title/detail plus an action button.

The backpack grid currently chunks entries into three columns in this base snapshot. The agreed target for inventory/base item grids is five columns; migrate that layout deliberately as part of the presentation work, not by silently changing unrelated menu/activity grids.

Some visual tokens are already shared through `corrodeTileBackground()`, `corrodeCardTexture()`, `label()`, `descriptionLabel()`, and `technicalLabel()`. Reuse these foundations rather than creating a parallel style system.

## 8. Boundaries and invariants

- No changes to `GameStore`, SQLite schema, item counts, item IDs, recipes, loot tables, combat, raids, timers, cooldowns, or resource costs.
- No changes to the icon resolver, item-to-icon mappings, source artwork, archive processing, or icon asset retention.
- Do not delete unused item icons; they remain available as reserve artwork for future content.
- Do not redesign individual images as part of this card-system phase.
- Preserve click actions and accessibility descriptions when extracting card builders.
- Preserve existing content and state indicators; only their presentation may be reorganized.
- Do not force activity/art tiles, navigation tiles, section cards, and inventory cells to share identical geometry.
- The first two implementation passes apply shared shells to the existing role builders. Remaining one-off surfaces can be migrated incrementally when their visual role is clear.

## 9. Migration plan

1. Freeze the visual tokens and role definitions in this document.
2. Extract shared `CorrodeCard` and `CorrodeCardFrame` shells and apply them to structurally similar card builders without changing their actions or content.
3. Migrate the structurally similar menu/workbench/image-menu tiles to one navigation-tile profile.
4. Migrate inventory/info/action tiles to their respective profiles, keeping item identity and actions unchanged.
5. Keep grid geometry parent-owned and set inventory/base item grids to five columns.
6. Migrate section and activity/art cards through the frame/section profiles while preserving distinct content, image overlays, timers, and claim controls.
7. Compare screenshots on the same device before/after each migration stage.
8. Verify narrow-screen text wrapping, icon fit, touch targets, selected/disabled states, timers, badges, and action controls.
9. Run the existing release build workflow only after the presentation diff and behavior parity checks pass.

## 10. Acceptance criteria

- All migrated card roles use shared card shells and retain their role-specific geometry, visual tokens, and state rules.
- Each role can have its own geometry and content composition.
- Inventory and base item grids show five equal-width cards per row.
- Item icon, title, quantity, and action areas never overlap.
- Selected state uses the established orange accent; idle cards remain dark.
- Card surfaces retain the dark card texture; button surfaces retain their separate lighter texture.
- No unrelated gameplay, storage, item mapping, or release behavior changes.
- Existing card interactions and dynamic indicators continue to work.
- The change is visually checked on a phone-sized viewport before merge.

## 11. Explicitly deferred

- Full item detail screens or new item metadata.
- New rarity colors, item category color systems, or decorative gradients.
- Replacing all dialogs/popups with cards.
- A generic registry for every image used by the app.
- Changes to icon catalog architecture or source artwork.
- Gameplay redesign or inventory data-model changes.

This document is the implementation contract for the current draft PR. It does not authorize gameplay changes or flattening every screen into one card shape.


## Implementation pass 3

Extended the shared card shells to the remaining reusable panel and report surfaces identified in the follow-up audit:

- Generic textured panels now use `CorrodeCard` while retaining their existing color, texture, radius, and padding.
- Battle-message report entries now use `CorrodeCard`, preserving the technical typography, action coloring, spacing, and message order.
- Battle loot gained/lost item tiles now use `CorrodeCard`, preserving the green/red state borders, six-column result grid, icon sizing, and labels.

No gameplay state, item IDs, loot calculations, message persistence, or dialog behavior was changed. The audit remains open for any additional one-off surfaces and device-level visual review.


## Implementation pass 4

A further source audit found several standalone card-shaped containers. They now use the shared `CorrodeCard` shell:

- Farm/activity popup shell, retaining its dark surface, border, padding, and top/start content alignment.
- Discovered NPC base/raid target entries, retaining their compact layout and action controls.
- Storage transfer dialog panel, retaining its orange outline, centered content, and existing stepper/buttons.

The changes are presentation-only. Popup behavior, raid actions, storage amounts, and transfer operations remain unchanged.
