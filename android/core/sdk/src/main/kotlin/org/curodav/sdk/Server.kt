package org.curodav.sdk

import org.curodav.sdk.api.api

/** What the server can do beyond the first phone apps, such as `finance.limits`. */
suspend fun CurodavClient.serverFeatures(): Set<String> = api.server().features.toSet()

/**
 * The Curo plugins and parts that are on (`curofinn`, `habits`, `contacts`...), as Settings, Plugins on the web left them. Since Curo 7
 * (D55) a plugin that is off answers no API either (404 `plugin_off`): its data stays on the server, so an app hides what is off and
 * keeps what it holds. Null when the server could not say (away, or an older server), which apps read as "show everything".
 */
suspend fun CurodavClient.pluginsOn(): Set<String>? = runCatching { api.server().modules.toSet().takeIf { it.isNotEmpty() } }.getOrNull()
