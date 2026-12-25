# CORRODE typography — draft migration notes

## Existing implementation captured from the base branch

This draft starts from `push-infrastructure` at
`35c6c32801440b4f642df80998a9c8d7c5c5cb1a`. No production branch files are
changed by this work; all changes live on `draft/typography-standardized`.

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

## Shared typography scale in this draft

The implementation deliberately stays small: `CorrodeTypography.Size` contains
only eight named steps — 8, 10, 12, 13, 15, 18, 24 and 32sp — plus one
normalization function for transitional values.

The existing `label`, `descriptionLabel` and `technicalLabel` helpers keep
their current font-family, color, weight and padding behavior. Their default
sizes now use named constants, and their explicit size arguments are
normalized to the nearest supported step. All 96 numeric size overrides found
in these helper calls were replaced with named constants in this pass.

Direct `TextView.textSize` assignments in `MainActivity.kt` also use named
constants. No global autosizing, new dependencies, font-family changes,
container geometry changes or gameplay changes are introduced.

## Remaining verification

1. Audit text-size assignments outside `MainActivity.kt` and distinguish
   actual UI text from unrelated numeric values.
2. Build the release variant and inspect the screens on a device.
3. Review any visual differences caused by mapping legacy sizes to the
   nearest shared step before merging.

This remains a draft until the build and visual review are complete.
