pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = "curo-android"
include(":core:sdk", ":design-system", ":apps:mini", ":apps:plack", ":apps:sound", ":apps:purse", ":apps:feeds", ":apps:pineart")
