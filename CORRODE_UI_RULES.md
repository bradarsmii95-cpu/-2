# CORRODE UI fitting and build-time rule

## Non-negotiable rule
New UI and visual assets must be normalized before they enter the release APK. The APK must not discover, calculate, or repair visual fitting after a view is displayed.

## Runtime UI
- Use shared factories: `label()`, `button()`, and `cardIcon()`; do not create one-off icon/text/button styling where a shared factory applies.
- All icon views use a fixed inset and `FIT_CENTER`; no `addOnLayoutChangeListener`, size-proportional padding, or post-layout correction.
- Text uses the shared typography scale and fixed padding. Components that can contain variable text must declare their line limit and ellipsize behavior at creation.
- Buttons must explicitly define padding and minimum dimensions; do not rely on platform-default Button insets or minimum sizes.
- Cards use shared card shells and fixed dp geometry. Full-bleed artwork is explicitly marked as artwork and may use `CENTER_CROP`; it is not treated as an icon.
- Avoid runtime layout listeners, repeated measure-driven fitting, and per-child animation work.

## GitHub / release preparation
- Asset dimensions, transparent margins, icon canvas, compression, and format conversion belong in GitHub Actions before Gradle packages resources.
- New assets must be copied into their final app resource location and normalized there; the APK receives ready-to-display files.
- Keep source/archive assets intact as future-content reserves. Build-time output may be regenerated; source assets are not destructively rewritten.
- CI must reject newly introduced runtime fitting listeners or unapproved direct icon implementations.
- Device-dependent screen placement still uses Android's normal dp layout at runtime; only content fitting and asset preparation are precomputed. This preserves compatibility across different phone sizes without runtime image-repair logic.
