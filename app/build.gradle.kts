import java.awt.AlphaComposite
import java.awt.RenderingHints
import java.awt.image.BufferedImage
import java.io.File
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

val prepareCorrodeUiAssets by tasks.registering {
    group = "corrode"
    description = "Prepares normalized UI image resources using the JDK before Android packaging."
    val sourceFolders = listOf(
        file("src/main/assets/item_icons"),
        file("src/main/assets/armor_icons")
    )
    val gasMask = file("src/main/assets/gas_mask.png")
    inputs.files(sourceFolders.filter { it.exists() }.flatMap { it.walkTopDown().filter(File::isFile).toList() })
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
        logger.lifecycle("Prepared ${manifest.size} CORRODE UI images with JDK ImageIO.")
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
