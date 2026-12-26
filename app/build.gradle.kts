import java.awt.AlphaComposite
import java.awt.Color
import java.awt.RenderingHints
import java.awt.geom.Path2D
import java.awt.image.BufferedImage
import java.io.File
import java.util.zip.ZipFile
import javax.imageio.ImageIO
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val corrodeUiGeneratedRes = layout.buildDirectory.dir("generated/corrodeUi/res")
val corrodeUiGeneratedRoot = layout.buildDirectory.dir("generated/corrodeUi")
val releaseStoreFile = System.getenv("ANDROID_KEYSTORE_PATH")
val rustorePushProjectId = providers.gradleProperty("rustorePushProjectId").orElse("").get()
val escapedRuStoreProjectId = rustorePushProjectId
    .replace("\\", "\\\\")
    .replace("\"", "\\\"")

android {
    namespace = "ru.oxide.offline"
    compileSdk = 35

    sourceSets.getByName("main").res.srcDir(corrodeUiGeneratedRes)

    defaultConfig {
        applicationId = "ru.oxide.offline"
        minSdk = 23
        targetSdk = 35
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        versionCode = System.getenv("APP_VERSION_CODE")?.toIntOrNull() ?: 1
        versionName = System.getenv("APP_VERSION") ?: "0.1.0"
        buildConfigField("String", "RUSTORE_PUSH_PROJECT_ID", "\"$escapedRuStoreProjectId\"")
    }

    buildFeatures {
        buildConfig = true
    }

    signingConfigs {
        create("release") {
            if (!releaseStoreFile.isNullOrBlank()) {
                storeFile = file(releaseStoreFile)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.getByName("release")
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    sourceSets.getByName("main").kotlin.srcDir(layout.buildDirectory.dir("generated/source/corrodeDrawableRegistry/main/kotlin"))
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

fun corrodeWritePng(image: BufferedImage, target: File) {
    target.parentFile.mkdirs()
    check(ImageIO.write(image, "png", target)) { "JDK PNG writer unavailable: $target" }
    check(target.isFile && target.length() > 0) { "Failed to write prepared artwork: $target" }
}

fun corrodeIconImage(source: BufferedImage): BufferedImage {
    val scale = minOf(512.0 / source.width, 512.0 / source.height, 1.0)
    val width = maxOf(1, (source.width * scale).toInt())
    val height = maxOf(1, (source.height * scale).toInt())
    val output = BufferedImage(width, height, BufferedImage.TYPE_INT_ARGB)
    val graphics = output.createGraphics()
    graphics.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC)
    graphics.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY)
    graphics.drawImage(source, 0, 0, width, height, null)
    graphics.dispose()
    return output
}

fun corrodeInstallHazmatLayers(repositoryRoot: File, outputDir: File) {
    val sourceDir = File(repositoryRoot, "assets/characters/hazmat")
    val skins = mapOf(
        "blue" to "hazmatsuit_scientist.png",
        "arctic" to "hazmatsuit_scientist_arctic.png"
    )
    val polygons = linkedMapOf(
        "head" to listOf(438 to 24, 600 to 24, 642 to 90, 646 to 190, 620 to 258, 570 to 278, 470 to 270, 430 to 220, 425 to 100),
        "torso" to listOf(390 to 218, 438 to 205, 480 to 235, 590 to 230, 650 to 205, 690 to 250, 710 to 420, 704 to 570, 670 to 665, 600 to 665, 470 to 650, 400 to 625, 380 to 500),
        "arm_l_upper" to listOf(405 to 220, 450 to 225, 475 to 265, 445 to 345, 405 to 425, 360 to 495, 320 to 530, 285 to 515, 300 to 445, 335 to 350, 370 to 275),
        "arm_l_forearm" to listOf(285 to 485, 330 to 505, 315 to 555, 292 to 620, 270 to 670, 245 to 670, 230 to 630, 242 to 560, 260 to 515),
        "arm_r_upper" to listOf(620 to 220, 665 to 225, 710 to 280, 755 to 355, 790 to 430, 810 to 490, 780 to 525, 742 to 495, 710 to 430, 675 to 350, 640 to 295),
        "arm_r_forearm" to listOf(770 to 465, 810 to 480, 832 to 535, 850 to 585, 850 to 625, 830 to 645, 805 to 620, 785 to 575, 770 to 525),
        "leg_l_upper" to listOf(395 to 545, 470 to 555, 535 to 575, 545 to 720, 535 to 815, 490 to 860, 420 to 840, 390 to 760, 385 to 650),
        "leg_l_lower" to listOf(415 to 785, 490 to 820, 505 to 900, 500 to 985, 490 to 1025, 445 to 1040, 410 to 1015, 395 to 960, 400 to 870),
        "leg_r_upper" to listOf(525 to 560, 600 to 555, 690 to 545, 705 to 650, 700 to 770, 675 to 850, 610 to 865, 550 to 830, 525 to 740),
        "leg_r_lower" to listOf(565 to 805, 650 to 820, 680 to 885, 690 to 960, 690 to 1005, 660 to 1035, 615 to 1030, 590 to 995, 575 to 925)
    )
    skins.forEach { (skin, filename) ->
        val sourceFile = File(sourceDir, filename)
        check(sourceFile.isFile) { "Missing hazmat artwork source: $sourceFile" }
        val source = ImageIO.read(sourceFile) ?: error("Unsupported hazmat artwork: $sourceFile")
        check(source.width == 1080 && source.height == 1080) { "Unexpected hazmat image size: ${source.width}x${source.height}" }
        val sourcePixels = source.getRGB(0, 0, source.width, source.height, null, 0, source.width)
        polygons.forEach { (part, points) ->
            val mask = BufferedImage(source.width, source.height, BufferedImage.TYPE_BYTE_GRAY)
            val path = Path2D.Double()
            points.forEachIndexed { index, point ->
                if (index == 0) path.moveTo(point.first.toDouble(), point.second.toDouble())
                else path.lineTo(point.first.toDouble(), point.second.toDouble())
            }
            path.closePath()
            val maskGraphics = mask.createGraphics()
            maskGraphics.color = Color.WHITE
            maskGraphics.fill(path)
            maskGraphics.dispose()
            val maskRaster = mask.raster
            val layerPixels = sourcePixels.copyOf()
            for (index in layerPixels.indices) {
                val coverage = maskRaster.getSample(index % source.width, index / source.width, 0)
                val alpha = layerPixels[index] ushr 24
                val maskedAlpha = alpha * coverage / 255
                layerPixels[index] = (layerPixels[index] and 0x00ffffff) or (maskedAlpha shl 24)
            }
            val layer = BufferedImage(source.width, source.height, BufferedImage.TYPE_INT_ARGB)
            layer.setRGB(0, 0, source.width, source.height, layerPixels, 0, source.width)
            corrodeWritePng(layer, File(outputDir, "hazmat_${skin}_${part}.png"))
        }
    }
}

val prepareCorrodeUiAssets by tasks.registering {
    group = "corrode"
    description = "Prepares normalized UI image resources using the JDK before Android packaging."
    val sourceFolders = listOf(
        file("src/main/assets/item_icons"),
        file("src/main/assets/armor_icons")
    )
    val gasMask = file("src/main/assets/gas_mask.png")
    val iconArchives = listOf("Айтемы.zip", "Компоненты.zip", "Ресурсы.zip", "объекты ,структуры.zip", "шмот.zip")
        .map { rootProject.file(it) }
    val hazmatSources = fileTree(rootProject.file("assets/characters/hazmat")) { include("*.png") }
    inputs.files(sourceFolders.filter { it.exists() }.flatMap { it.walkTopDown().filter(File::isFile).toList() })
    inputs.files(iconArchives)
    inputs.files(hazmatSources)
    if (gasMask.exists()) inputs.file(gasMask)
    outputs.dir(corrodeUiGeneratedRoot)

    doLast {
        val outputRoot = corrodeUiGeneratedRoot.get().asFile
        outputRoot.deleteRecursively()
        val drawable = File(outputRoot, "res/drawable-nodpi").apply { mkdirs() }
        val candidates = mutableListOf<Pair<String, File>>()
        sourceFolders.forEach { folder ->
            if (folder.exists()) {
                val group = if (folder.name == "item_icons") "item" else "armor"
                folder.walkTopDown().filter { it.isFile && it.extension.lowercase() in setOf("png", "jpg", "jpeg", "bmp", "gif") }
                    .forEach { candidates += group to it }
            }
        }
        if (gasMask.isFile) candidates += "armor" to gasMask
        check(candidates.isNotEmpty()) { "No CORRODE source icons found; refusing empty prepared resources." }

        val usedNames = mutableSetOf<String>()
        val manifest = mutableListOf<String>()
        candidates.sortedBy { it.second.path }.forEach { (group, source) ->
            val input = ImageIO.read(source) ?: error("Unsupported or unreadable image: $source")
            val bounds = input.getRGB(0, 0, input.width, input.height, null, 0, input.width)
            var minX = input.width
            var minY = input.height
            var maxX = -1
            var maxY = -1
            for (y in 0 until input.height) for (x in 0 until input.width) {
                if ((bounds[y * input.width + x] ushr 24) != 0) {
                    minX = minOf(minX, x); minY = minOf(minY, y)
                    maxX = maxOf(maxX, x); maxY = maxOf(maxY, y)
                }
            }
            check(maxX >= minX && maxY >= minY) { "Image has no visible pixels: $source" }
            val cropped = input.getSubimage(minX, minY, maxX - minX + 1, maxY - minY + 1)
            val scale = minOf(448.0 / cropped.width, 448.0 / cropped.height, 1.0)
            val width = maxOf(1, (cropped.width * scale).toInt())
            val height = maxOf(1, (cropped.height * scale).toInt())
            val prepared = BufferedImage(512, 512, BufferedImage.TYPE_INT_ARGB)
            val graphics = prepared.createGraphics()
            graphics.composite = AlphaComposite.Src
            graphics.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC)
            graphics.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY)
            graphics.drawImage(cropped, (512 - width) / 2, (512 - height) / 2, width, height, null)
            graphics.dispose()

            val safeStem = source.nameWithoutExtension.lowercase().replace(Regex("[^a-z0-9_]+"), "_").trim('_')
            val name = "corrode_prepared_${group}_${safeStem}.png"
            check(usedNames.add(name)) { "Duplicate prepared resource name: $name" }
            check(ImageIO.write(prepared, "png", File(drawable, name))) { "JDK PNG writer unavailable" }
            manifest += "${source.relativeTo(projectDir).invariantSeparatorsPath} -> $name"
        }
                File(outputRoot, "corrode_ui_manifest.txt").writeText(manifest.joinToString("\n") + "\n")

        // Existing Android drawable files take precedence over archive copies with the same resource name.
        val existingDrawableNames = fileTree(file("src/main/res")) { include("drawable*/**/*") }
            .files.map { it.name.substringBeforeLast('.') }.toSet()

        val archives = listOf("Айтемы.zip", "Компоненты.zip", "Ресурсы.zip", "объекты ,структуры.zip", "шмот.zip")
        var installedCount = 0
        archives.forEach { archiveName ->
            val archive = rootProject.file(archiveName)
            check(archive.isFile) { "Missing game icon archive: $archiveName" }
            ZipFile(archive).use { zip ->
                val entries = zip.entries()
                while (entries.hasMoreElements()) {
                    val entry = entries.nextElement()
                    val lowerEntryName = entry.name.lowercase()
                    if (entry.isDirectory || !listOf(".png", ".jpg", ".jpeg", ".webp").any { lowerEntryName.endsWith(it) }) continue
                    val rawStem = File(entry.name).nameWithoutExtension.lowercase()
                    val stem = rawStem.replace(Regex("[^a-z0-9]+"), "_").trim('_')
                    if (stem.isBlank() || stem == "box_wooden_large" || "icon_$stem" in existingDrawableNames) continue
                    val decoded = zip.getInputStream(entry).use { ImageIO.read(it) }
                        ?: error("Unsupported image in $archiveName: ${entry.name}")
                    val target = File(drawable, "icon_${stem}.png")
                    corrodeWritePng(corrodeIconImage(decoded), target)
                    installedCount++
                }
            }
        }

        fun applySelectedArtwork(sourceRelative: String, targetName: String) {
            val source = rootProject.file(sourceRelative)
            check(source.isFile) { "Missing selected artwork: $source" }
            val decoded = ImageIO.read(source) ?: error("Unsupported selected artwork: $source")
            corrodeWritePng(corrodeIconImage(decoded), File(drawable, targetName))
            logger.lifecycle("Applied selected artwork: $sourceRelative -> $targetName")
        }

        listOf(
            "rifle.semiauto.png" to "icon_rifle_semiauto.png",
            "pistol.semiauto.png" to "icon_pistol_semiauto.png",
            "pistol.revolver.png" to "icon_pistol_revolver.png",
            "ammo.rocket.basic.png" to "icon_ammo_rocket_basic.png",
            "smg.2.png" to "icon_smg.png",
            "speargun.png" to "icon_harpoon.png",
            "speargun.spear.png" to "icon_ammo_harpoon.png"
        ).forEach { (source, target) -> applySelectedArtwork("app/src/main/assets/item_icons/$source", target) }

        val aliases = mapOf(
            "bow" to "bow_hunting", "large_furnace" to "furnace_large", "c4" to "explosive_timed",
            "satchel" to "explosive_satchel", "molotov" to "grenade_molotov", "ak47" to "rifle_ak",
            "medkit" to "largemedkit", "syringe" to "syringe_medical", "knife" to "knife_combat",
            "pickaxe_stone" to "stone_pickaxe", "revolver" to "pistol_revolver",
            "semi_rifle" to "rifle_semiauto", "smg" to "smg"
        )
        aliases.forEach { (alias, source) ->
            val sourceFile = File(drawable, "icon_${source}.png")
            val targetFile = File(drawable, "icon_${alias}.png")
            if (sourceFile.isFile && !targetFile.exists()) sourceFile.copyTo(targetFile)
        }

        val iconCandidates = mapOf(
            "rocket" to listOf("ammo_rocket_basic", "rocket", "rocket_ammo"),
            "ammo_rocket_basic" to listOf("rocket", "ammo_rocket_basic", "rocket_ammo"),
            "arrow" to listOf("arrow_wooden", "arrow"),
            "ammo_556" to listOf("ammo_rifle", "ammo_rifle_556", "ammo_556"),
            "ammo_pistol" to listOf("ammo_pistol", "ammo_pistol_9mm", "ammo_9mm"),
            "revolver" to listOf("pistol_beretta", "pistol_deagle", "pistol_revolver", "revolver")
        )
        iconCandidates.forEach { (alias, candidates) ->
            val target = File(drawable, "icon_${alias}.png")
            if (!target.exists()) candidates.firstOrNull { File(drawable, "icon_${it}.png").isFile }?.let {
                File(drawable, "icon_${it}.png").copyTo(target)
            }
        }

        listOf("bow", "c4", "satchel", "molotov", "ak47", "revolver", "smg").forEach { required ->
            val target = File(drawable, "icon_${required}.png")
            check(target.isFile && target.length() > 0) { "Missing mapped game icon: $required" }
        }
        listOf("arrow", "ammo_556", "ammo_pistol").forEach { optional ->
            if (!File(drawable, "icon_${optional}.png").isFile) logger.lifecycle("NOTICE: $optional artwork absent; UI placeholder retained.")
        }

        val furnace = File(drawable, "icon_furnace.png")
        if (!furnace.exists()) {
            listOf("furnace_small", "furnace_icon", "furnace_wood", "furnace").firstOrNull {
                File(drawable, "icon_${it}.png").isFile
            }?.let { File(drawable, "icon_${it}.png").copyTo(furnace) }
        }

        applySelectedArtwork("app/src/main/assets/gas_mask.png", "icon_hazmatsuit.png")
        mapOf(
            "burlap.headwrap.png" to "icon_armor_cloth.png",
            "coffeecan.helmet.png" to "icon_armor_roadsign.png",
            "wood.armor.helmet.png" to "icon_armor_wood.png",
            "metal.facemask.png" to "icon_armor_metal.png"
        ).forEach { (source, target) -> applySelectedArtwork("app/src/main/assets/armor_icons/$source", target) }
        applySelectedArtwork("app/src/main/assets/item_icons/diving.wetsuit.png", "icon_diving_suit.png")

        corrodeInstallHazmatLayers(rootProject.projectDir, drawable)
        logger.lifecycle("Prepared $installedCount archived game icons and selected CORRODE artwork with Kotlin/JDK ImageIO.")

    }
}

val corrodeDrawableRegistryDir = layout.buildDirectory.dir("generated/source/corrodeDrawableRegistry/main/kotlin")

// Build-time registry: every drawable name is resolved to R.drawable before APK packaging.
// Runtime screens use integer resource IDs directly; they never search the Android resource table.
val generateCorrodeDrawableRegistry by tasks.registering {
    group = "corrode"
    description = "Generates a compile-time registry for all packaged drawable resources."
    val sourceRes = file("src/main/res")
    val generatedRes = corrodeUiGeneratedRes.get().asFile
    inputs.files(fileTree(sourceRes) { include("drawable*/**/*") })
    inputs.files(fileTree(generatedRes) { include("drawable*/**/*") })
    outputs.dir(corrodeDrawableRegistryDir)
    dependsOn(prepareCorrodeUiAssets)

    doLast {
        val names = (listOf(sourceRes, generatedRes))
            .filter { it.exists() }
            .flatMap { root ->
                root.walkTopDown().filter { file ->
                    file.isFile && file.parentFile.name.startsWith("drawable")
                }.map { file ->
                    val rawName = if (file.name.endsWith(".9.png")) file.name.removeSuffix(".9.png")
                        else file.nameWithoutExtension
                    rawName
                }.toList()
            }
            .filter { it.matches(Regex("[a-z][a-z0-9_]*")) }
            .distinct()
            .sorted()
        check(names.isNotEmpty()) { "No drawable resources found for the CORRODE registry." }
        val output = corrodeDrawableRegistryDir.get().file("ru/oxide/offline/CorrodeDrawableRegistry.kt").asFile
        output.parentFile.mkdirs()
        val entries = names.joinToString(",\n") { name -> "        \"$name\" to R.drawable.$name" }
        output.writeText(
            "package ru.oxide.offline\n\n" +
            "internal object CorrodeDrawableRegistry {\n" +
            "    private val ids: Map<String, Int> = mapOf(\n$entries\n    )\n" +
            "    fun id(name: String): Int = ids[name] ?: 0\n" +
            "}\n"
        )
        logger.lifecycle("Generated compile-time drawable registry: ${names.size} resources.")
    }
}

val verifyCorrodeUiArchitecture by tasks.registering {
    group = "verification"
    description = "Rejects post-layout visual fitting callbacks in Kotlin source."
    val kotlinSources = fileTree("src/main/java") { include("**/*.kt") }
    inputs.files(kotlinSources)
    doLast {
        val forbidden = listOf(
            Regex("\\baddOnLayoutChangeListener\\s*\\("),
            Regex("\\bOnLayoutChangeListener\\b"),
            Regex("\\baddOnGlobalLayoutListener\\s*\\("),
            Regex("\\bOnGlobalLayoutListener\\b"),
            Regex("\\bdoOnLayout\\s*\\("),
            Regex("\\bdoOnNextLayout\\s*\\("),
            Regex("\\bgetIdentifier\\s*\\(")
        )
        val violations = mutableListOf<String>()
        kotlinSources.files.forEach { source ->
            source.readLines().forEachIndexed { index, line ->
                if (forbidden.any { it.containsMatchIn(line) }) {
                    violations += "${source.relativeTo(projectDir).invariantSeparatorsPath}:${index + 1}: forbidden runtime UI fitting/resource lookup API"
                }
            }
        }
        check(violations.isEmpty()) { violations.joinToString("\n") }
        logger.lifecycle("CORRODE runtime fitting guard passed.")
    }
}

tasks.named("preBuild").configure {
    dependsOn(prepareCorrodeUiAssets, generateCorrodeDrawableRegistry, verifyCorrodeUiArchitecture)
}

dependencies {
    implementation("ru.rustore.sdk:pushclient:7.6.1")
    implementation("androidx.core:core:1.16.0")

    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
}
// CORRODE release marker: pixel-art storage crate resource source corrected.
// All game artwork preparation is performed by Kotlin Gradle tasks with JDK ImageIO.
