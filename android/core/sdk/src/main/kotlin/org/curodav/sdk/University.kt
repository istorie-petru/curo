package org.curodav.sdk

import kotlinx.serialization.Serializable
import org.curodav.sdk.api.api

/** The coming class: `start` and `end` are the server's own time, `2026-12-02T10:00`; what is not known is an empty text. */
@Serializable
data class NextClass(val title: String = "", val discipline: String = "", val kind: String = "", val start: String = "", val end: String = "",
                     val room: String = "", val event_uid: String = "")

/** The coming exam, deadline or homework: a day, and for an exam its hours, `09:00` or empty. */
@Serializable
data class NextDue(val title: String = "", val discipline: String = "", val kind: String = "", val date: String = "", val start: String = "",
                   val end: String = "", val room: String = "", val event_uid: String = "", val task_uid: String = "")

/** Everything is null without a current semester. */
@Serializable
data class UniversityNext(val semester: String? = null, val next_class: NextClass? = null, val next_due: NextDue? = null)

/** Server 5.9.0 and newer, with `read:university`; an older one answers 404. */
suspend fun CurodavClient.universityNext(): UniversityNext =
    reshape(api.universityNext(), org.curodav.sdk.api.UniversityNext.serializer(), UniversityNext.serializer())
