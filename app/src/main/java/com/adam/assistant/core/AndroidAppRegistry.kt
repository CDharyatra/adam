package com.adam.assistant.core

import android.content.Context
import android.content.Intent

/** Installed launchable apps, with aliases and explicit ambiguity handling. */
class AndroidAppRegistry(
    private val context: Context,
    private val knownApps: LaunchableApps = LaunchableApps()
) : AppRegistry {

    override fun resolve(name: String): AppTarget? = matches(name).singleOrNull()

    override fun candidates(name: String): List<AppTarget> =
        matches(name).takeIf { it.size > 1 }.orEmpty()

    private fun matches(raw: String): List<AppTarget> {
        val query = raw.trim()
        if (query.isEmpty()) return emptyList()
        val pm = context.packageManager
        val known = when (val lookup = knownApps.resolve(query)) {
            is AppLookup.Found -> listOf(lookup.app)
            is AppLookup.Ambiguous -> lookup.apps
            AppLookup.NotFound -> emptyList()
        }.map { AppTarget(it.name, it.packageName) }

        // OEM-renamed and otherwise unknown launchers are matched by their
        // exact visible label. Substring label matching would guess too often.
        val byLabel = pm.queryIntentActivities(
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0
        ).filter { it.loadLabel(pm).toString().equals(query, ignoreCase = true) }
            .map {
                AppTarget(
                    name = it.loadLabel(pm).toString(),
                    packageName = it.activityInfo.packageName
                )
            }

        return (known + byLabel)
            .distinctBy { it.packageName }
            .filter { target ->
                !target.packageName.isNullOrBlank() &&
                    pm.getLaunchIntentForPackage(target.packageName) != null
            }
            .sortedBy { it.name.lowercase() }
    }
}
