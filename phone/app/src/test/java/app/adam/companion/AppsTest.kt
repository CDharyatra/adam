package app.adam.companion

import org.junit.Assert.assertEquals
import org.junit.Test

class AppsTest {
    private fun app(label: String) = App(label, "pkg.${label.lowercase().replace(" ", "")}")
    private val installed = listOf("YouTube", "YT Music", "WhatsApp", "WhatsApp Business", "Maps",
        "Play Store", "Play Games", "Camera", "Samsung Notes").map(::app)

    private fun found(name: String) = when (val match = Apps.match(name, installed)) {
        is Match.One -> listOf(match.app.label)
        is Match.Several -> match.apps.map { it.label }
        Match.Nothing -> emptyList()
    }

    @Test fun theExactNameWins() {
        assertEquals(listOf("YouTube"), found("youtube"))
        assertEquals(listOf("YouTube"), found("You Tube"))
        assertEquals(listOf("WhatsApp"), found("whatsapp"))
    }

    @Test fun partOfANameIsEnoughWhenOnlyOneAppHasIt() {
        assertEquals(listOf("Samsung Notes"), found("notes"))
        assertEquals(listOf("Maps"), found("google maps"))
    }

    @Test fun severalMatchesAreAllReturnedToAskAbout() {
        assertEquals(listOf("Play Store", "Play Games"), found("play"))
    }

    @Test fun anAppThatIsNotThereIsNotGuessed() {
        for (name in listOf("netflix", "pay", "a", "")) assertEquals(name, emptyList<String>(), found(name))
    }
}
