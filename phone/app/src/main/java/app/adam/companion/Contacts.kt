package app.adam.companion

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.ContactsContract.CommonDataKinds.Phone

/** Finds a person by spoken name and calls them. Numbers stay on the phone. */
object Contacts {
    data class Person(val name: String, val number: String, val main: Boolean)

    /** Who a spoken name could mean: the exact name, else names containing all its words. */
    fun match(spoken: String, people: List<Person>): List<Person> {
        val wanted = words(spoken)
        if (wanted.isEmpty()) return emptyList()
        val found = people.filter { words(it.name) == wanted }
            .ifEmpty { people.filter { words(it.name).containsAll(wanted) } }
        // one entry per person, their main number first
        return found.sortedByDescending { it.main }.distinctBy { it.name.lowercase() }
    }

    private fun words(text: String) = text.lowercase().split(Regex("[^\\p{L}\\p{N}]+"))
        .filter { it.isNotEmpty() }

    private fun all(context: Context): List<Person> = context.contentResolver.query(
        Phone.CONTENT_URI, arrayOf(Phone.DISPLAY_NAME, Phone.NUMBER, Phone.IS_SUPER_PRIMARY),
        null, null, null)?.use { row ->
        buildList {
            while (row.moveToNext()) {
                val name = row.getString(0) ?: continue
                val number = row.getString(1) ?: continue
                add(Person(name, number, row.getInt(2) != 0))
            }
        }
    }.orEmpty()

    fun find(context: Context, spoken: String): Outcome {
        val found = match(spoken, all(context))
        return when (found.size) {
            0 -> Outcome("missing")
            1 -> Outcome("found", found[0].name)
            else -> Outcome("ambiguous", options = found.map { it.name })
        }
    }

    fun call(context: Context, name: String): Outcome {
        val person = match(name, all(context)).singleOrNull() ?: return Outcome("failed")
        return try {
            context.startActivity(
                Intent(Intent.ACTION_CALL, Uri.fromParts("tel", person.number, null))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            Outcome("calling", person.name)
        } catch (e: RuntimeException) {
            Outcome("failed", person.name)
        }
    }
}
