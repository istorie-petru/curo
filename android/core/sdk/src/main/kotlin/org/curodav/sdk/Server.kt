package org.curodav.sdk

import org.curodav.sdk.api.api

/** What the server can do beyond the first phone apps, such as `finance.limits`. */
suspend fun CurodavClient.serverFeatures(): Set<String> = api.server().features.toSet()

/**
 * The Curo plugins and parts that are on (`curofinn`, `habits`, `contacts`...), as Settings, Plugins on the web left them. A plugin only
 * decides what is visible: its data stays and the API keeps answering, so an app hides what the web hides and loses nothing. Null
 * when the server could not say (away, or an older server), which apps read as "show everything".
 */
suspend fun CurodavClient.pluginsOn(): Set<String>? = runCatching { api.server().modules.toSet().takeIf { it.isNotEmpty() } }.getOrNull()
