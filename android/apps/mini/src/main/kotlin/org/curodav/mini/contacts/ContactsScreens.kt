package org.curodav.mini.contacts

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Contacts
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import org.curodav.design.CurodavConfirmDialog
import org.curodav.design.CurodavEmpty
import org.curodav.design.CurodavMoreOptions
import org.curodav.design.CurodavPage
import org.curodav.design.CurodavSectionHeader
import org.curodav.design.CurodavSpacing
import org.curodav.design.CurodavTopBar
import org.curodav.design.tr
import org.curodav.mini.R
import org.curodav.mini.contacts.data.ContactQueue
import org.curodav.sdk.ContactAddress
import org.curodav.sdk.ContactEmail
import org.curodav.sdk.ContactItem
import org.curodav.sdk.ContactPhone

/** The contacts under More: the list, one contact, and the form. Editing works offline; the changes wait in More, Changes waiting. */
@Composable
fun ContactsScreen(vm: ContactsViewModel, back: () -> Unit) {
    val state by vm.state.collectAsState()
    BackHandler(enabled = state.open != null || state.editing != null) { vm.back() }
    val editing = state.editing
    val open = state.open?.let { uid -> state.list.firstOrNull { it.uid == uid } }
    when {
        editing != null -> ContactForm(editing, vm)
        open != null -> ContactDetail(open, vm)
        else -> ContactList(state, vm, back)
    }
}

@Composable
private fun ContactList(state: ContactsState, vm: ContactsViewModel, back: () -> Unit) {
    Scaffold(
        topBar = { CurodavTopBar(tr(R.string.contacts), onBack = back) }, contentWindowInsets = WindowInsets(0),
        floatingActionButton = { FloatingActionButton({ vm.newContact() }) { Icon(Icons.Filled.Add, tr(R.string.new_contact)) } },
    ) { pad ->
        Column(Modifier.padding(pad).fillMaxSize()) {
            val warning = state.problem.ifEmpty { if (state.needsPairing) tr(R.string.this_phone_was_paired_before_contacts) else "" }
            if (warning.isNotEmpty()) Text(warning, Modifier.padding(CurodavSpacing.Lg), color = MaterialTheme.colorScheme.error)
            OutlinedTextField(state.query, vm::search, Modifier.fillMaxWidth().padding(horizontal = CurodavSpacing.Lg), singleLine = true, label = { Text(tr(R.string.search_names_numbers_emails)) },
                trailingIcon = { if (state.query.isNotEmpty()) IconButton({ vm.search("") }) { Icon(Icons.Filled.Close, tr(R.string.clear)) } })
            val groups = ContactQueue.grouped(state.shown)
            CurodavPage(state.page, vm::refresh, tr(R.string.your_contacts)) {
            LazyColumn(Modifier.fillMaxSize()) {
                if (groups.isEmpty()) item { if (state.query.isEmpty()) CurodavEmpty(Icons.Filled.Contacts, tr(R.string.people_you_know_show_here)) else CurodavEmpty(tr(R.string.nobody_matches), Modifier.fillMaxWidth()) }
                groups.forEach { (letter, people) ->
                    item(key = "h$letter") { CurodavSectionHeader(letter) }
                    items(people, key = { it.uid }) { c ->
                        ListItem(headlineContent = { Text(c.full_name) }, supportingContent = { Text(subtitle(c)) }, modifier = Modifier.clickable { vm.show(c.uid) })
                    }
                }
            }
            }
        }
    }
}

private fun subtitle(c: ContactItem) = listOf(c.org, c.phones.firstOrNull()?.value.orEmpty()).filter { it.isNotBlank() }.joinToString(" · ")

/** The usual kinds of a number or an address in the apps' language; one the person typed stays theirs. */
private fun kind(type: String) = when (type.lowercase()) {
    "mobile" -> tr(R.string.kind_mobile); "home" -> tr(R.string.kind_home); "work" -> tr(R.string.kind_work); "other" -> tr(R.string.kind_other); else -> type
}

@Composable
private fun ContactDetail(c: ContactItem, vm: ContactsViewModel) {
    val context = LocalContext.current
    var confirm by remember { mutableStateOf(false) }
    fun go(intent: Intent) { runCatching { context.startActivity(intent) } }
    Scaffold(topBar = {
        CurodavTopBar(c.full_name, onBack = { vm.show(null) }) {
            IconButton({ vm.edit(c) }) { Icon(Icons.Filled.Edit, tr(R.string.edit)) }
            IconButton({ confirm = true }) { Icon(Icons.Filled.Delete, tr(R.string.delete)) }
        }
    }, contentWindowInsets = WindowInsets(0)) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState())) {
            @Composable
            fun line(label: String, value: String, click: (() -> Unit)? = null) {
                if (value.isBlank()) return
                ListItem(headlineContent = { Text(value) }, supportingContent = { Text(label) }, modifier = if (click != null) Modifier.clickable(onClick = click) else Modifier)
            }
            line(tr(R.string.also_called), c.pseudonym)
            line(tr(R.string.honorary_title), c.title)
            line(tr(R.string.organization), listOf(c.role, c.org).filter { it.isNotBlank() }.joinToString(tr(R.string.at)))
            c.phones.forEach { p -> line(kind(p.type), p.value) { go(Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + Uri.encode(p.value)))) } }
            c.emails.forEach { e -> line(kind(e.type), e.value) { go(Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:" + e.value))) } }
            c.websites.forEach { w -> line(kind(w.type), w.url) { go(Intent(Intent.ACTION_VIEW, Uri.parse(if ("://" in w.url) w.url else "https://${w.url}"))) } }
            c.addresses.forEach { a ->
                val text = listOf(a.street, a.extended, listOf(a.postal_code, a.city).filter { it.isNotBlank() }.joinToString(" "), a.region, a.country).filter { it.isNotBlank() }.joinToString(", ")
                line(kind(a.type), text) { go(Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(text)))) }
            }
            line(tr(R.string.birthday), c.birthday)
            line(tr(R.string.notes), c.notes)
        }
    }
    if (confirm) CurodavConfirmDialog(tr(R.string.delete_2, c.full_name), tr(R.string.it_goes_from_the_server_and_from_androids), tr(R.string.delete), danger = true,
        onConfirm = { confirm = false; vm.delete(c.uid) }, onDismiss = { confirm = false })
}

@Composable
private fun ContactForm(start: ContactItem, vm: ContactsViewModel) {
    var c by remember { mutableStateOf(start) }
    val phone = c.phones.ifEmpty { listOf(ContactPhone()) }
    val mail = c.emails.ifEmpty { listOf(ContactEmail()) }
    val address = c.addresses.firstOrNull() ?: ContactAddress()
    @Composable
    fun field(label: String, value: String, keyboard: androidx.compose.foundation.text.KeyboardOptions = androidx.compose.foundation.text.KeyboardOptions.Default, change: (String) -> Unit) =
        OutlinedTextField(value, change, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true, keyboardOptions = keyboard)
    Scaffold(topBar = {
        CurodavTopBar(if (start.uid.isEmpty()) tr(R.string.new_contact) else tr(R.string.edit_contact), onBack = { vm.edit(null) }) { TextButton({ vm.save(c) }) { Text(tr(R.string.save)) } }
    }, contentWindowInsets = WindowInsets(0)) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(CurodavSpacing.Lg), verticalArrangement = Arrangement.spacedBy(CurodavSpacing.Md)) {
            field(tr(R.string.full_name), c.full_name) { c = c.copy(full_name = it) }
            field(tr(R.string.organization), c.org) { c = c.copy(org = it) }
            field(tr(R.string.role), c.role) { c = c.copy(role = it) }
            val numbers = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Phone)
            val emails = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Email)
            phone.forEachIndexed { i, p ->
                Row(horizontalArrangement = Arrangement.spacedBy(CurodavSpacing.Sm)) {
                    Column(Modifier.weight(1f)) { field(tr(R.string.phone, kind(p.type)), p.value, numbers) { v -> c = c.copy(phones = phone.toMutableList().also { it[i] = p.copy(value = v) }) } }
                }
            }
            TextButton({ c = c.copy(phones = phone + ContactPhone("Mobile")) }) { Text(tr(R.string.add_a_phone)) }
            mail.forEachIndexed { i, e -> field(tr(R.string.email, kind(e.type)), e.value, emails) { v -> c = c.copy(emails = mail.toMutableList().also { it[i] = e.copy(value = v) }) } }
            TextButton({ c = c.copy(emails = mail + ContactEmail("Home")) }) { Text(tr(R.string.add_an_email)) }
            field(tr(R.string.birthday_2000_05_17_or_05_17), c.birthday) { c = c.copy(birthday = it) }
            OutlinedTextField(c.notes, { c = c.copy(notes = it) }, Modifier.fillMaxWidth(), label = { Text(tr(R.string.notes)) }, minLines = 2)
            CurodavMoreOptions {
                field(tr(R.string.also_called), c.pseudonym) { c = c.copy(pseudonym = it) }
                field(tr(R.string.honorary_title), c.title) { c = c.copy(title = it) }
                field(tr(R.string.street), address.street) { v -> c = c.copy(addresses = listOf(address.copy(street = v)) + c.addresses.drop(1)) }
                field(tr(R.string.city), address.city) { v -> c = c.copy(addresses = listOf(address.copy(city = v)) + c.addresses.drop(1)) }
                field(tr(R.string.postal_code), address.postal_code) { v -> c = c.copy(addresses = listOf(address.copy(postal_code = v)) + c.addresses.drop(1)) }
                field(tr(R.string.country), address.country) { v -> c = c.copy(addresses = listOf(address.copy(country = v)) + c.addresses.drop(1)) }
            }
        }
    }
}

/** The two switches that put Curodav's contacts and events into Android; each asks Android for its permissions first. */
@Composable
fun PhoneSettings(vm: ContactsViewModel) {
    val state by vm.state.collectAsState()
    val contacts = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions()) { vm.contactsOnPhone(true, it.values.all { ok -> ok }) }
    val calendar = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions()) { vm.calendarOnPhone(true, it.values.all { ok -> ok }) }
    CurodavSectionHeader(tr(R.string.on_this_phone))
    org.curodav.design.CurodavSwitchRow(tr(R.string.contacts_in_android), state.contactsOnPhone, { on ->
        if (on) contacts.launch(arrayOf(android.Manifest.permission.READ_CONTACTS, android.Manifest.permission.WRITE_CONTACTS)) else vm.contactsOnPhone(false)
    }, state.phoneNote.takeIf { state.contactsOnPhone && it.isNotEmpty() } ?: tr(R.string.names_on_calls_and_on_the_watch_in_a))
    if (state.contactsOnPhone) org.curodav.design.CurodavSwitchRow(tr(R.string.only_with_a_number_or_email), state.onlyReachable, { vm.onlyReachable(it) },
        tr(R.string.contacts_with_neither_stay_in_curodav_mini))
    org.curodav.design.CurodavSwitchRow(tr(R.string.calendar_in_android), state.calendarOnPhone, { on ->
        if (on) calendar.launch(arrayOf(android.Manifest.permission.READ_CALENDAR, android.Manifest.permission.WRITE_CALENDAR)) else vm.calendarOnPhone(false)
    }, state.calendarNote.takeIf { state.calendarOnPhone && it.isNotEmpty() }
        ?: tr(R.string.your_events_in_the_watch_and_the_calendar))
}
