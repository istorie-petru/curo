package org.curodav.sdk

import org.curodav.sdk.api.api

/** What the server can do beyond the first phone apps, such as `finance.limits`. */
suspend fun CurodavClient.serverFeatures(): Set<String> = api.server().features.toSet()
