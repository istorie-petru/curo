plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.library) apply false
    alias(libs.plugins.kotlin.android) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
    alias(libs.plugins.roborazzi) apply false
}

// Each app has its own version (release.properties, release-names.txt, D52): Music "5.6.0.0" with the code name "Ephesus" while
// Mini stays at "4.6.0.0" Delphi. The key names the app as its APK does (curo-<key>-<version>.apk): plack's flavour finn is
// Movies, its flavour read is Library and keeps the key plack.
// versionCode = release * 1,000,000 + web major * 10,000 + minor * 100 + patch, so each app's code always rises.
val curodavRelease = java.util.Properties().apply { rootProject.file("release.properties").inputStream().use { load(it) } }
val webVersion = curodavRelease.getProperty("web").trim()
val releaseNames = rootProject.file("release-names.txt").readLines(Charsets.UTF_8).map { it.trim() }.filter { it.isNotEmpty() && !it.startsWith("#") }
val (webMajor, webMinor, webPatch) = webVersion.split(".").map { it.toInt() }
require(webMinor < 100 && webPatch < 100) { "web version parts must stay under 100" }
fun appKey(module: String, flavor: String) = if (flavor.isEmpty() || flavor == "read") module else flavor
fun appProp(key: String, name: String) = curodavRelease.getProperty("$key.$name")?.trim()
    ?: if (name == "released") "" else error("release.properties has no $key.$name: every app needs its own release and minServer")

subprojects {
    plugins.withId("com.android.application") {
        extensions.configure<com.android.build.api.dsl.ApplicationExtension> {
            // Read by CurodavRelease in design-system (meta-data in its manifest); the variants below fill them per app.
            defaultConfig {
                listOf("curodavApp", "curodavCodeName", "curodavRelease", "curodavMinServer", "curodavReleased").forEach { manifestPlaceholders[it] = "" }
                manifestPlaceholders["curodavWeb"] = webVersion
            }
        }
        extensions.getByType(com.android.build.api.variant.ApplicationAndroidComponentsExtension::class.java).onVariants { variant ->
            val key = appKey(name, variant.flavorName.orEmpty())
            val release = appProp(key, "release").toInt()
            val code = release * 1_000_000 + webMajor * 10_000 + webMinor * 100 + webPatch
            variant.outputs.forEach { it.versionCode.set(code); it.versionName.set("$release.$webVersion") }
            variant.manifestPlaceholders.put("curodavApp", key)
            variant.manifestPlaceholders.put("curodavRelease", release.toString())
            variant.manifestPlaceholders.put("curodavCodeName", releaseNames[(release - 1) % releaseNames.size])
            variant.manifestPlaceholders.put("curodavMinServer", appProp(key, "minServer"))
            variant.manifestPlaceholders.put("curodavReleased", appProp(key, "released"))
        }
    }
}

// Every APK that changed is also copied to apk/<version>-<date>/ (debug builds to apk/debug/<version>-<date>/), so a
// day's folder holds only the apps that need updating on the phone. Apps at the same version share a folder; the file
// name says which app it is.
subprojects {
    plugins.withId("com.android.application") {
        extensions.getByType(com.android.build.api.variant.ApplicationAndroidComponentsExtension::class.java).onVariants { variant ->
            // One module can make two apps (plack: Curoread and Curofinn): the flavour names the APK, Curoread keeps "plack".
            val flavor = variant.flavorName.orEmpty()
            val app = appKey(name, flavor)
            val type = variant.buildType ?: variant.name
            val cap = variant.name.replaceFirstChar { it.uppercase() }
            val version = variant.outputs.first().versionName
            val built = layout.buildDirectory.dir(if (flavor.isEmpty()) "outputs/apk/$type" else "outputs/apk/$flavor/$type")
            val root = rootProject.layout.projectDirectory.dir("apk").asFile
            val folder = if (type == "release") root else root.resolve(type)
            val keep = tasks.register("keep${cap}Apk") {
                // Depending on the assemble task keeps a failed build from copying an older APK.
                dependsOn("assemble$cap")
                doLast {
                    built.get().asFile.listFiles { file -> file.extension == "apk" }.orEmpty().forEach { apk ->
                        val suffix = (if (type == "release") "" else "-$type") + (if ("unsigned" in apk.name) "-unsigned" else "")
                        val name = "curo-$app-${version.get()}$suffix.apk"
                        val last = folder.listFiles { file -> file.isDirectory }.orEmpty()
                            .map { it.resolve(name) }.filter { it.isFile }.maxByOrNull { it.lastModified() }
                        if (last != null && last.readBytes().contentEquals(apk.readBytes())) {
                            logger.lifecycle("APK: $app unchanged since ${last.relativeTo(rootDir)}")
                        } else {
                            val target = folder.resolve("${version.get()}-${java.time.LocalDate.now()}/$name")
                            apk.copyTo(target, overwrite = true)
                            logger.lifecycle("APK: ${target.relativeTo(rootDir)}")
                        }
                    }
                }
            }
            tasks.matching { it.name == "assemble$cap" }.configureEach { finalizedBy(keep) }
        }
    }
}
