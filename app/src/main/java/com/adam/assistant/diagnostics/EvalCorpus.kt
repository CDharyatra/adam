package com.adam.assistant.diagnostics

import com.adam.assistant.core.AssistantCommand

/**
 * Human-authored evaluation corpus for Task 10's STT branch comparison.
 *
 * The format is deliberately dependency-free (tab-separated text, `#` comments)
 * so it is trivially JVM-testable and can be authored by hand next to the held-out
 * recordings. There is **no** WER fixture shipped in the repo: authoritative
 * numbers require held-out speech the user records on the phone, and a
 * self-authored TTS clip must never be presented as a WER result.
 *
 * Line format (fields separated by a single TAB):
 *
 * ```
 * id <TAB> audio-file <TAB> reference text <TAB> expected-action <TAB> target <TAB> k=v;k=v
 * ```
 *
 *  - `expected-action` is an [AssistantCommand.Action] name, or `NONE` for an
 *    utterance that must **not** produce an executable plan (abstention).
 *  - `target` is the expected primary target; `-` or empty means "don't check".
 *  - params are `key=value` pairs separated by `;`; `-` or empty means none.
 *
 * Unknown action names throw, so a corpus typo can never be silently scored as a
 * pass.
 */
object EvalCorpus {

    data class EvalClip(
        val id: String,
        val audio: String,
        val reference: String,
        /** null means "no executable route expected" (abstain / not a command). */
        val expectedAction: AssistantCommand.Action?,
        /** null means the target is not asserted. */
        val expectedTarget: String?,
        val expectedParams: Map<String, String>
    )

    class CorpusFormatException(message: String) : IllegalArgumentException(message)

    /** Parses the tab-separated corpus, rejecting malformed or ambiguous lines. */
    fun parse(text: String): List<EvalClip> {
        val clips = ArrayList<EvalClip>()
        val seen = HashSet<String>()
        text.lineSequence().forEachIndexed { index, raw ->
            val lineNo = index + 1
            val line = raw.trim()
            if (line.isEmpty() || line.startsWith("#")) return@forEachIndexed
            val parts = raw.trimEnd('\r').split('\t')
            if (parts.size < 3) {
                throw CorpusFormatException(
                    "line $lineNo: need at least id<TAB>audio<TAB>reference, got ${parts.size} field(s)"
                )
            }
            val id = parts[0].trim()
            val audio = parts[1].trim()
            val reference = parts[2].trim()
            if (id.isEmpty()) throw CorpusFormatException("line $lineNo: empty id")
            if (audio.isEmpty()) throw CorpusFormatException("line $lineNo: empty audio file")
            if (reference.isEmpty()) throw CorpusFormatException("line $lineNo: empty reference text")
            if (!seen.add(id)) throw CorpusFormatException("line $lineNo: duplicate id '$id'")

            val action = parseAction(parts.getOrNull(3), lineNo)
            val target = parts.getOrNull(4)?.trim()?.takeIf { it.isNotEmpty() && it != "-" }
            val params = parseParams(parts.getOrNull(5), lineNo)

            clips += EvalClip(id, audio, reference, action, target, params)
        }
        return clips
    }

    /** Projects the corpus into the scorer's case model. */
    fun toCases(clips: List<EvalClip>): List<TranscriptionEval.Case> =
        clips.map {
            TranscriptionEval.Case(
                id = it.id,
                reference = it.reference,
                expectedAction = it.expectedAction,
                expectedTarget = it.expectedTarget,
                expectedParams = it.expectedParams
            )
        }

    private fun parseAction(field: String?, lineNo: Int): AssistantCommand.Action? {
        val value = field?.trim().orEmpty()
        if (value.isEmpty() || value.equals("NONE", ignoreCase = true)) return null
        return try {
            AssistantCommand.Action.valueOf(value.uppercase())
        } catch (_: IllegalArgumentException) {
            throw CorpusFormatException(
                "line $lineNo: unknown action '$value' (use an Action name or NONE)"
            )
        }
    }

    private fun parseParams(field: String?, lineNo: Int): Map<String, String> {
        val value = field?.trim().orEmpty()
        if (value.isEmpty() || value == "-") return emptyMap()
        val out = LinkedHashMap<String, String>()
        for (pair in value.split(';')) {
            val trimmed = pair.trim()
            if (trimmed.isEmpty()) continue
            val eq = trimmed.indexOf('=')
            if (eq <= 0) throw CorpusFormatException("line $lineNo: bad param '$trimmed' (want key=value)")
            val key = trimmed.substring(0, eq).trim()
            val v = trimmed.substring(eq + 1).trim()
            if (key.isEmpty()) throw CorpusFormatException("line $lineNo: empty param key in '$trimmed'")
            out[key] = v
        }
        return out
    }
}
