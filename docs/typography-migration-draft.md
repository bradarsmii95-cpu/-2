# CORRODE typography — draft migration notes

## Existing implementation captured from the base branch

This draft starts from `push-infrastructure` at
`d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`. No production branch files are
changed by this work; all changes live on `draft/centralized-typography`.

### Font assets and their current roles

- `fonts/ussr_stencil.ttf` — primary UI / emphasized labels.
- `fonts/sofia_sans_extra_condensed.ttf` — descriptions and regular labels.
- `fonts/luculent.ttf` — technical text and battle reports.

### Existing shared helpers

The base branch defines three `MainActivity` helpers:

- `label(text, size = 15sp, bold = false, color = ...)`: regular text uses
  Sofia Sans Extra Condensed; bold text switches to USSR Stencil.
- `descriptionLabel(text, size = 12sp, ...)`: Sofia Sans Extra Condensed.
- `technicalLabel(text, size = 12sp, ...)`: Luculent.

All three clean display text and apply local padding. Call sites can override
size, weight and color. Buttons independently use USSR Stencil at 13sp.

### Existing size landscape observed in MainActivity

The source contains direct TextView sizes in addition to the helpers. Values
include 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 22, 24, 25 and 34sp.
This includes compact item/crafting labels, HUD and navigation text, dialog
content, technical labels and large symbols. Several TextViews set a typeface
directly; some use the system default. Therefore changing only the three
helpers would not yet migrate every text element.

The recent battle-report adjustment is part of the baseline: report heading
15sp and report body 13sp.

## New centralized layer in this draft

`CorrodeTypography` is the single place for semantic roles and their default
rules:

- PRIMARY
- DESCRIPTION
- TECHNICAL
- BUTTON

Each role owns its default size, allowed fitting range, color and font family.
The current helper signatures remain compatible with existing call sites:
legacy explicit sizes and colors are passed through as overrides rather than
silently changing the current screens.

The shared `label`, `descriptionLabel`, `technicalLabel` and `button`
builders now delegate their typography setup to the central layer.

## Geometry-aware sizing

The central layer supports optional AndroidX TextView autosizing. When
`fitAvailableGeometry = true` is selected by a caller, the measured TextView
bounds determine the final size within that role's configured minimum and
maximum. AndroidX is already a project dependency and supports the project's
minSdk 23.

Autosizing is opt-in at this stage. It is deliberately not forced onto every
existing text element: many compact labels have intentionally small sizes,
and turning autosizing on globally could enlarge them or change established
layouts. Each screen/component should be migrated with its actual container
geometry and visual hierarchy in view.

## Remaining work before this can replace the old rules

1. Inventory and migrate remaining direct `textSize` / `setTypeface`
   assignments to semantic roles.
2. Decide which individual containers should opt into geometry-aware fitting;
   verify multiline, ellipsized and single-line labels separately.
3. Review role ranges against actual device screenshots, including the
   thin Luculent report font and the 15sp/13sp report hierarchy.
4. Remove transitional per-call size overrides only after their visual
   replacements have been checked.
5. Build and test on device before merging anything into the game branch.

This is a draft architecture and migration surface, not a completed visual
migration. It intentionally preserves the current game rendering while
establishing a central place to move the rules into.


## Standardized size pass

The shared scale is limited to eight steps: 8, 10, 12, 13, 15, 18, 24 and 32sp. Existing helper call-site overrides are normalized to the nearest step centrally, so old one-off values no longer create a separate scale. Direct TextView sizes in MainActivity use the same named tokens. Role defaults are 15sp primary, 12sp description, 13sp technical/report and 13sp buttons. Font-family assignments and layout geometry remain unchanged; global autosizing is not enabled.
