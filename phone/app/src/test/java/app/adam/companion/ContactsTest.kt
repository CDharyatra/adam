package app.adam.companion

import app.adam.companion.Contacts.Person
import org.junit.Assert.assertEquals
import org.junit.Test

class ContactsTest {
    private val people = listOf(
        Person("Mum", "1", false), Person("Rahul Sharma", "2", false),
        Person("Rahul Kumar", "3", false), Person("Priya", "4", false), Person("Priya", "5", true))

    private fun names(said: String) = Contacts.match(said, people).map { it.name }

    @Test fun exactNameWins() = assertEquals(listOf("Mum"), names("mum"))

    @Test fun twoPeopleAreBothReturned() =
        assertEquals(listOf("Rahul Sharma", "Rahul Kumar"), names("Rahul"))

    @Test fun aFullNamePicksOne() = assertEquals(listOf("Rahul Kumar"), names("rahul kumar"))

    @Test fun onePersonWithTwoNumbersIsOnePersonAndTheMainOneIsUsed() =
        assertEquals("5", Contacts.match("priya", people).single().number)

    @Test fun aChatLinkCarriesTheDigitsAndTheWords() =
        assertEquals("https://wa.me/919800000000?text=I%27ll%20be%20late%20%26%20tired",
            Contacts.chatLink("+91 98000-00000", "I'll be late & tired"))

    @Test fun aNumberWithoutACountryCodeGetsNoLink() =
        assertEquals(null, Contacts.chatLink("9800000000", "hi"))

    @Test fun nobodyIsNobody() = assertEquals(emptyList<String>(), names("Asha"))
}
