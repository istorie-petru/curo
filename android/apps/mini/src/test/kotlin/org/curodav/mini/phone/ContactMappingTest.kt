package org.curodav.mini.phone

import org.curodav.sdk.ContactEmail
import org.curodav.sdk.ContactItem
import org.curodav.sdk.ContactPhone
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ContactMappingTest {
    @Test fun aNameIsSplitSoTheTitleNeverStandsAlone() {
        assertEquals(Mapping.Name("Ion Luca Caragiale", "Ion Luca", "Caragiale"), Mapping.name(ContactItem("a", full_name = " Ion  Luca Caragiale ", title = "Dr.")))
        assertEquals(Mapping.Name("Madonna", "Madonna", ""), Mapping.name(ContactItem("b", full_name = "Madonna", title = "Prof.")))
    }

    @Test fun aContactWithoutANameGoesByItsPseudonymOrOrganization() {
        assertEquals("Nae", Mapping.name(ContactItem("c", pseudonym = "Nae", org = "Uni")).display)
        assertEquals("Uni", Mapping.name(ContactItem("d", title = "Dr.", org = "Uni")).display)
    }

    @Test fun onlyAContactWithANumberOrEmailIsReachable() {
        assertFalse(Mapping.reachable(ContactItem("e", full_name = "No Way", title = "Dr.")))
        assertFalse(Mapping.reachable(ContactItem("f", phones = listOf(ContactPhone(value = " ")))))
        assertTrue(Mapping.reachable(ContactItem("g", phones = listOf(ContactPhone(value = "+40 700 000 000")))))
        assertTrue(Mapping.reachable(ContactItem("h", emails = listOf(ContactEmail(value = "a@b.ro")))))
    }
}
