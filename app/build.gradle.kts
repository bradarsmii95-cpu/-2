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
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

val prepareCorrodeUiAssets by tasks.registering(Exec::class) {
    group = "corrode"
    description = "Prepares deterministic, normalized UI image resources before Android packaging."
    inputs.dir("app/src/main/assets/item_icons")
    inputs.dir("app/src/main/assets/armor_icons")
    inputs.file("app/src/main/assets/gas_mask.png")
    inputs.file("scripts/prepare_ui_assets.py")
    outputs.dir(corrodeUiGeneratedRoot)
    commandLine(
        "python3",
        rootProject.file("scripts/prepare_ui_assets.py").absolutePath,
        "--output",
        corrodeUiGeneratedRoot.get().asFile.absolutePath
    )
}

val verifyCorrodeUiArchitecture by tasks.registering(Exec::class) {
    group = "verification"
    description = "Rejects runtime layout-fitting callbacks in CORRODE source."
    inputs.dir("app/src/main/java")
    inputs.file("scripts/check_ui_runtime_fitting.py")
    commandLine("python3", rootProject.file("scripts/check_ui_runtime_fitting.py").absolutePath)
}

tasks.named("preBuild").configure {
    dependsOn(prepareCorrodeUiAssets, verifyCorrodeUiArchitecture)
}

dependencies {
    implementation("ru.rustore.sdk:pushclient:7.6.1")
    implementation("androidx.core:core:1.16.0")

    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
}
// CORRODE release marker: pixel-art storage crate resource source corrected.
