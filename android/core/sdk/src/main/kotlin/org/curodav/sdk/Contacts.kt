package org.curodav.sdk

import io.ktor.client.call.body
import io.ktor.client.request.delete
import io.ktor.client.request.get
import io.ktor.client.request.parameter
import io.ktor.client.request.patch
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.http.ContentType
import io.ktor.http.contentType
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import org.curodav.sdk.api.api
import org.curodav.sdk.api.Contact as ServerContact

@Serializable data class ContactPhone(val type: String = "Mobile", val value: String = "")
@Serializable data class ContactEmail(val type: String = "Home", val value: String = "")
@Serializable data class ContactSite(val type: String = "Other", val url: String = "")
@Serializable
data class ContactAddress(val type: String = "Home", val po_box: String = "", val extended: String = "", val street: String = "", val city: String = "",
                          val region: String = "", val postal_code: String = "", val country: String = "")

/** A contact as the server sends it. Tags, social profiles and the photo itself stay on the web; `photo_version` names the photo. */
@Serializable
data class ContactItem(
    val uid: String, val full_name: String = "", val pseudonym: String = "", val title: String = "", val role: String = "", val org: String = "",
    val phones: List<ContactPhone> = emptyList(), val emails: List<ContactEmail> = emptyList(), val websites: List<ContactSite> = emptyList(),
    val addresses: List<ContactAddress> = emptyList(), val birthday: String = "", val notes: String = "", val photo_version: String = "",
    val archived: Boolean = false, val updated_at: String = "",
)

fun ServerContact.kept() = reshape(this, ServerContact.serializer(), ContactItem.serializer())

/** Needs a token with `read:contacts`; a phone paired before contacts existed answers 403 until it is paired again. */
suspend fun CurodavClient.contacts(): List<ContactItem> = api.listContacts().items.map { it.kept() }

suspend fun CurodavClient.createContact(fields: JsonObject): ContactItem = api.createContact(contract(fields, org.curodav.sdk.api.ContactBody.serializer())).kept()

suspend fun CurodavClient.changeContact(uid: String, fields: JsonObject): ContactItem = api.changeContact(uid, contract(fields, org.curodav.sdk.api.ContactBody.serializer())).kept()

suspend fun CurodavClient.deleteContact(uid: String) { api.deleteContact(uid) }

/** The photo; [version] keeps a changed photo out of the cache. */
suspend fun CurodavClient.contactPhoto(uid: String, version: String): ByteArray =
    check(http.get(url("contacts/$uid/photo")) { authorize(this); parameter("v", version) }).body()
