package com.adam.assistant.diagnostics

/**
 * Word/character error-rate primitives for Task 10's STT evaluation.
 *
 * Pure Kotlin with no Android dependency so the whole measurement layer is
 * JVM-testable. Corpus-level WER/CER are computed from **summed** edit distances
 * over **summed** reference lengths (the standard definition), not by averaging
 * per-utterance rates — averaging per-utterance rates over-weights short clips.
 */
object EvalMetrics {

    /** Lower-cased, punctuation-stripped, whitespace-collapsed text. */
    fun normalize(text: String): String =
        text.lowercase()
            .replace(Regex("[^\\p{L}\\p{N}\\s']"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()

    fun wordTokens(text: String): List<String> =
        normalize(text).let { if (it.isEmpty()) emptyList() else it.split(' ') }

    /** Character tokens with whitespace removed (space-insensitive CER). */
    fun charTokens(text: String): List<Char> =
        normalize(text).replace(" ", "").toList()

    /** Levenshtein distance over two generic token sequences. */
    fun <T> editDistance(reference: List<T>, hypothesis: List<T>): Int {
        if (reference.isEmpty()) return hypothesis.size
        if (hypothesis.isEmpty()) return reference.size
        var prev = IntArray(hypothesis.size + 1) { it }
        var cur = IntArray(hypothesis.size + 1)
        for (i in 1..reference.size) {
            cur[0] = i
            for (j in 1..hypothesis.size) {
                val cost = if (reference[i - 1] == hypothesis[j - 1]) 0 else 1
                cur[j] = minOf(
                    prev[j] + 1,        // deletion
                    cur[j - 1] + 1,     // insertion
                    prev[j - 1] + cost  // substitution
                )
            }
            val tmp = prev; prev = cur; cur = tmp
        }
        return prev[hypothesis.size]
    }

    /** Word error rate for one utterance. Both empty => 0.0; empty reference => 1.0. */
    fun wer(reference: String, hypothesis: String): Double =
        rate(editDistance(wordTokens(reference), wordTokens(hypothesis)), wordTokens(reference).size)

    /** Character error rate for one utterance. */
    fun cer(reference: String, hypothesis: String): Double =
        rate(editDistance(charTokens(reference), charTokens(hypothesis)), charTokens(reference).size)

    private fun rate(distance: Int, refLength: Int): Double = when {
        refLength == 0 -> if (distance == 0) 0.0 else 1.0
        else -> distance.toDouble() / refLength
    }

    /**
     * Accumulates raw edit counts so a corpus WER/CER can be derived from totals.
     * [rate] is the corpus-level rate; [perUtterance] holds each clip's rate.
     */
    class Accumulator {
        private var wordEdits = 0
        private var wordRefs = 0
        private var charEdits = 0
        private var charRefs = 0
        val perUtterance = mutableListOf<Double>()
        var utterances = 0
            private set

        fun add(reference: String, hypothesis: String) {
            val refWords = wordTokens(reference)
            val refChars = charTokens(reference)
            wordEdits += editDistance(refWords, wordTokens(hypothesis))
            wordRefs += refWords.size
            charEdits += editDistance(refChars, charTokens(hypothesis))
            charRefs += refChars.size
            perUtterance += rate(
                editDistance(refWords, wordTokens(hypothesis)),
                refWords.size
            )
            utterances++
        }

        fun wordRate(): Double = when {
            wordRefs == 0 -> if (wordEdits == 0) 0.0 else 1.0
            else -> wordEdits.toDouble() / wordRefs
        }

        fun charRate(): Double = when {
            charRefs == 0 -> if (charEdits == 0) 0.0 else 1.0
            else -> charEdits.toDouble() / charRefs
        }
    }

    /** Nearest-rank percentile (0..1) over a non-empty sample; NaN when empty. */
    fun percentile(values: List<Double>, p: Double): Double {
        if (values.isEmpty()) return Double.NaN
        val sorted = values.sorted()
        val rank = kotlin.math.ceil(p * sorted.size).toInt().coerceIn(1, sorted.size)
        return sorted[rank - 1]
    }
}