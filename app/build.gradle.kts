import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.google.gms.google-services")
}

val releaseStoreFile = System.getenv("ANDROID_KEYSTORE_PATH")
val rustorePushProjectId = providers.gradleProperty("rustorePushProjectId").orElse("").get()
val escapedRuStoreProjectId = rustorePushProjectId
    .replace("\\", "\\\\")
    .replace("\"", "\\\"")

android {
    namespace = "ru.oxide.offline"
    compileSdk = 35

    defaultConfig {
        applicationId = "ru.oxide.offline"
        minSdk = 23
        targetSdk = 35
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

dependencies {
    implementation(platform("com.google.firebase:firebase-bom:34.19.0"))
    implementation("com.google.firebase:firebase-messaging")
    implementation("com.google.firebase:firebase-auth")
    implementation("com.google.firebase:firebase-functions")
    implementation("ru.rustore.sdk:pushclient:7.6.1")
    implementation("androidx.core:core:1.16.0")
}
