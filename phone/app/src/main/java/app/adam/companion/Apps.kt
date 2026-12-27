package app.adam.companion

import android.content.Context
import android.content.Intent

data class App(val label: String, val pkg: String)

sealed interface Match {
    data class One(val app: App) : Match
    data class Several(val apps: List<App>) : Match
    data object Nothing : Match
}

/** Finds the installed app a spoken name means. Only apps with a launcher icon are visible. */
object Apps {
    private val MAKERS = setOf("google", "samsung", "microsoft")

    private fun words(text: String) =
        text.lowercase().split(Regex("[^\\p{L}\\p{N}]+")).filter { it.isNotEmpty() }

    fun match(name: String, installed: List<App>): Match {
        var wanted = words(name)
        var found = search(wanted, installed)
        if (found.isEmpty() && wanted.size > 1 && wanted.first() in MAKERS) {  // "google maps"
            wanted = wanted.drop(1)
            found = search(wanted, installed)
        }
        val distinct = found.distinctBy { it.label.lowercase() }
        return when (distinct.size) {
            0 -> Match.Nothing
            1 -> Match.One(distinct.first())
            else -> Match.Several(distinct.take(4))
        }
    }

    private fun search(wanted: List<String>, installed: List<App>): List<App> {
        val squashed = wanted.joinToString("")
        if (squashed.length < 2) return emptyList()
        val exact = installed.filter { words(it.label).joinToString("") == squashed }
        if (exact.isNotEmpty()) return exact
        return installed.filter { app -> words(app.label).containsAll(wanted) }
    }

    fun installed(context: Context): List<App> {
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val packages = context.packageManager
        return packages.queryIntentActivities(launcher, 0).map {
            App(it.loadLabel(packages).toString(), it.activityInfo.packageName)
        }
    }
}
