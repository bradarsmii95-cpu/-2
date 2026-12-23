# CORRODE — baseline item-icon inventory

**Reference commit:** `d688c8d37ee258cf58b92bdb3bb77f6c32331c1d`  
**Branch:** `design/icon-system-v2`  
**Purpose:** record the existing UI-visible item keys and current mapping decisions before implementation. This document does not change application behavior.

## Counting and confidence

The current `categoryItems` lists contain **74 distinct item keys**. The audit's **76** is the union of category keys, display-name keys, runtime icon-map keys and craft-recipe keys. The two additional keys are now identified: `diving_suit` and `fat_animal` (both appear in the display-name map, but not in `categoryItems`). They are included below, bringing this inventory to 76 keys.

"Archive-derived" means the Kotlin/build mapping points to a normalized drawable candidate; it does **not** claim that the source image was visually inspected. Where the exact archive entry or final generated resource has not been confirmed from the workflow output, that limitation is stated. Explicit committed asset overrides are identified by exact path.

## Item inventory

| Item key | Display name | Current runtime alias / candidate | Current source / source path | Baseline status |
| `diving_suit` | Акваланг | `diving_suit` | `assets/item_icons/diving.wetsuit.png` (workflow creates `icon_diving_suit.webp`; runtime category key is `diving_tank`) | confirmed explicit artwork; additional display-name key outside category list |
| `fat_animal` | [no explicit display name] | `fat_animal` | archive candidate `fat_animal` | archive-derived alias used by `food`; direct UI-key status requires call-site check |
|---|---|---|---|---|
| wood | Дерево | `wood` | archive: wood | archive-derived; filename/image not yet individually verified |
| stone | Камень | `stones` | archive: stones | archive-derived; filename/image not yet individually verified |
| cloth | Ткань | `cloth` | archive: cloth | archive-derived; filename/image not yet individually verified |
| scrap | Скрап | `scrap` | archive: scrap | archive-derived; filename/image not yet individually verified |
| metal | Металл | `metal_fragments` | archive: metal_fragments | archive-derived; filename/image not yet individually verified |
| hqm | МВК | `metal_refined` | archive: metal_refined | archive-derived; filename/image not yet individually verified |
| fuel | Топливо | `lowgradefuel` | archive: lowgradefuel | archive-derived; filename/image not yet individually verified |
| food | Еда | `fat_animal` | archive: fat_animal | archive-derived; filename/image not yet individually verified |
| sulfur | Сера | `sulfur` | archive: sulfur | archive-derived; filename/image not yet individually verified |
| charcoal | Древесный уголь | `charcoal` | archive: charcoal | archive-derived; filename/image not yet individually verified |
| ore_metal | Металлическая руда | `metal_ore` | archive: metal_ore | archive-derived; filename/image not yet individually verified |
| ore_sulfur | Серная руда | `sulfur_ore` | archive: sulfur_ore | archive-derived; filename/image not yet individually verified |
| ore_hqm | МВК-руда | `hq_metal_ore` | archive: hq_metal_ore | archive-derived; filename/image not yet individually verified |
| metal_fragments | Фрагменты металла | `metal_fragments` | archive: metal_fragments | archive-derived; filename/image not yet individually verified |
| metal_ore | Металлическая руда | `metal_ore` | archive: metal_ore | archive-derived; filename/image not yet individually verified |
| hq_metal_ore | МВК-руда | `hq_metal_ore` | archive: hq_metal_ore | archive-derived; filename/image not yet individually verified |
| lowgradefuel | Топливо | `lowgradefuel` | archive: lowgradefuel | archive-derived; filename/image not yet individually verified |
| gears | Шестерни | `gears` | archive: gears | archive-derived; filename/image not yet individually verified |
| metal_blade | Металлическое лезвие | `metalblade` | archive: metalblade | archive-derived; filename/image not yet individually verified |
| metal_spring | Пружина | `metalspring` | archive: metalspring | archive-derived; filename/image not yet individually verified |
| propanetank | Баллон пропана | `propanetank` | archive: propanetank | archive-derived; filename/image not yet individually verified |
| rifle_body | Корпус винтовки | `riflebody` | archive: riflebody | archive-derived; filename/image not yet individually verified |
| smg_body | Корпус ПП | `smgbody` | archive: smgbody | archive-derived; filename/image not yet individually verified |
| semi_body | Полуавтоматический корпус | `semibody` | archive: semibody | archive-derived; filename/image not yet individually verified |
| sewing_kit | Швейный набор | `sewingkit` | archive: sewingkit | archive-derived; filename/image not yet individually verified |
| sheet_metal | Листовой металл | `sheetmetal` | archive: sheetmetal | archive-derived; filename/image not yet individually verified |
| rope | Верёвка | `rope` | archive: rope | archive-derived; filename/image not yet individually verified |
| tarp | Брезент | `tarp` | archive: tarp | archive-derived; filename/image not yet individually verified |
| tech_parts | Технические детали | `techparts` | archive: techparts | archive-derived; filename/image not yet individually verified |
| basic_blueprint_fragment | Фрагмент чертежа | `basicblueprintfragment` | archive: basicblueprintfragment | archive-derived; filename/image not yet individually verified |
| advanced_blueprint_fragment | Продвинутый фрагмент чертежа | `advancedblueprintfragment` | archive: advancedblueprintfragment | archive-derived; filename/image not yet individually verified |
| pipe | Труба | `metalpipe` | archive: metalpipe | archive-derived; filename/image not yet individually verified |
| roadsign | Дорожный знак | `roadsigns` | archive: roadsigns | archive-derived; filename/image not yet individually verified |
| large_furnace | Большая печь | `furnace_large` | archive: furnace_large | workflow alias; archive source needs confirmation |
| gunpowder | Порох | `gunpowder` | archive: gunpowder | archive-derived; filename/image not yet individually verified |
| molotov | Коктейль Молотова | `grenade_molotov` | archive: grenade_molotov | workflow alias |
| satchel | Сачель | `explosive_satchel` | archive: explosive_satchel | workflow alias |
| rocket | Ракета | `ammo_rocket_basic` | assets/item_icons/ammo.rocket.basic.png | confirmed explicit projectile artwork |
| c4 | Взрывчатка С4 | `explosive_timed` | archive: explosive_timed | workflow alias |
| windmill | Ветрогенератор | `generator_wind_scrap` | archive: generator_wind_scrap | archive-derived; filename/image not yet individually verified |
| battery | Большой аккумулятор | `battery` | none confirmed | unresolved; baseline placeholder until deliberate assignment |
| pickaxe_stone | Каменная кирка | `stone_pickaxe` | archive: stone_pickaxe | workflow alias |
| pickaxe | Железная кирка | `pickaxe` | archive: pickaxe | archive-derived; filename/image not yet individually verified |
| knife_bone | Костяной нож | `knife_bone` | none confirmed | unresolved; baseline placeholder until deliberate assignment |
| knife | Нож | `knife_combat` | archive: knife_combat | workflow alias |
| harpoon | Подводный гарпун | `harpoon` | assets/item_icons/speargun.png | confirmed explicit artwork |
| bow | Охотничий лук | `bow_hunting` | archive: bow_hunting | workflow alias |
| revolver | Револьвер | `pistol_revolver` | assets/item_icons/pistol.revolver.png | confirmed explicit artwork |
| semi_rifle | ПЭшка | `pistol_semiauto / rifle_semiauto` | assets/item_icons/pistol.semiauto.png AND rifle.semiauto.png | CONFLICT: Kotlin says pistol_semiauto; workflow alias says rifle_semiauto; visual intent unresolved |
| smg | СМГ | `smg` | assets/item_icons/smg.2.png | confirmed explicit override; audit's smg_mp5 alias stale |
| ak47 | АК-47 | `rifle_ak` | archive: rifle_ak | workflow alias |
| arrow | Стрелы | `arrow` | archive: arrow_wooden / arrow candidates | unresolved source candidates; preserve existing fallback behavior |
| ammo_pistol | Патроны 9мм | `ammo_pistol` | archive: ammo_pistol / ammo_pistol_9mm / ammo_9mm | candidate mapping; exact selected source not individually verified |
| ammo_harpoon | Гарпунные стрелы | `ammo_harpoon` | assets/item_icons/speargun.spear.png | confirmed explicit artwork |
| ammo_556 | Патроны 5.56 | `ammo_rifle` | archive: ammo_rifle / ammo_rifle_556 | candidate mapping; exact selected source not individually verified |
| hazmat | Противогаз | `hazmatsuit` | assets/gas_mask.png | confirmed explicit artwork |
| armor_cloth | Тканевая одежда | `armor_cloth` | assets/armor_icons/burlap.headwrap.png | confirmed explicit artwork |
| armor_wood | Деревянная броня | `armor_wood` | assets/armor_icons/wood.armor.helmet.png | confirmed explicit artwork |
| armor_roadsign | Сет дорожных знаков | `armor_roadsign` | assets/armor_icons/coffeecan.helmet.png | confirmed explicit artwork |
| armor_metal | МВК-броня | `armor_metal` | assets/armor_icons/metal.facemask.png | confirmed explicit artwork |
| wood_armor | Деревянная броня | `wood_armor` | not separately mapped | unresolved alias-like duplicate key; current fallback lookup only |
| roadsign_armor | Броня из дорожных знаков | `roadsign_armor` | not separately mapped | unresolved alias-like duplicate key; current fallback lookup only |
| metal_armor | Металлическая броня | `metal_armor` | not separately mapped | unresolved alias-like duplicate key; current fallback lookup only |
| bandage | Бинт | `bandage` | archive: bandage | archive-derived; filename/image not yet individually verified |
| medkit | Аптечка | `largemedkit` | archive: largemedkit | workflow alias |
| syringe | Шприц | `syringe_medical` | archive: syringe_medical | workflow alias |
| diving_tank | Акваланг | `diving_suit` | assets/item_icons/diving.wetsuit.png | confirmed explicit artwork; distinct gameplay key |
| keycard_green | Зелёная карта | `keycard_green` | archive: keycard_green | archive-derived; filename/image not yet individually verified |
| keycard_blue | Синяя карта | `keycard_blue` | archive: keycard_blue | archive-derived; filename/image not yet individually verified |
| keycard_red | Красная карта | `keycard_red` | archive: keycard_red | archive-derived; filename/image not yet individually verified |
| bed | Кровать | `bed` | not separately mapped | unresolved: no explicit workflow mapping found |
| sleepingbag | Спальник | `sleepingbag` | not separately mapped | unresolved: no explicit workflow mapping found |
| stash_small | Малый тайник | `stash_small` | not separately mapped | unresolved: no explicit workflow mapping found |
| dropbox | Ящик для сброса | `dropbox` | not separately mapped | unresolved: no explicit workflow mapping found |

## Important decisions still open

1. **semi_rifle / ПЭшка:** Kotlin runtime alias is `pistol_semiauto`; build workflow alias is `rifle_semiauto`. Both `pistol.semiauto.png` and `rifle.semiauto.png` are separately installed. The correct intended picture must be visually confirmed before selecting one.
2. **smg:** selected override is `smg.2.png`; ignore the stale `smg_mp5` audit alias.
3. **battery** and **knife_bone:** no selected source mapping found in inspected workflow steps. Keep baseline placeholder behavior until an explicit assignment is made.
4. **wood_armor / roadsign_armor / metal_armor:** these are additional UI keys alongside the canonical `armor_wood / armor_roadsign / armor_metal`; they currently have no explicit alias in `itemIcons`. Their actual usage and fallback behavior must be traced before deciding whether they are legacy duplicate keys or need catalog entries.
5. **bed / sleepingbag / stash_small / dropbox:** present in the equipment UI list, but no explicit item icon mapping was found in the inspected map/workflow segment. Their baseline drawable resolution must be checked before classifying as placeholders.
6. **arrow and ammo:** candidate lists exist in the workflow, but the actual generated output must be confirmed from a build artifact/log. Do not substitute unrelated artwork.

## Next validation required

- Retrieve the audit's exact 76-key list and reconcile the two-key difference.
- Inspect the original source images for the two semi-auto candidates and all explicit overrides.
- Inspect archive contents or the baseline generated drawable outputs to confirm exact source filenames and image identity for archive-derived rows.
- Trace fallback behavior for every unresolved/duplicate key through `itemIconDrawable` and its callers.
- Only after these checks, freeze the canonical catalog and schema. No application code has been changed.
