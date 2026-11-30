package com.adam.assistant.diagnostics

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class EvalMetricsTest {

    @Test
    fun `normalize lowercases strips punctuation and collapses whitespace`() {
        assertEquals("open spotify now", EvalMetrics.normalize("  Open, Spotify!!  now. "))
        assertEquals("what's the time", EvalMetrics.normalize("What's the time?"))
    }

    @Test
    fun `word tokens split on whitespace`() {
        assertEquals(listOf("open", "spotify"), EvalMetrics.wordTokens("Open Spotify"))
        assertTrue(EvalMetrics.wordTokens("   ").isEmpty())
    }

    @Test
    fun `edit distance handles empty and identical sequences`() {
        assertEquals(0, EvalMetrics.editDistance(listOf("a", "b"), listOf("a", "b")))
        assertEquals(3, EvalMetrics.editDistance(emptyList<String>(), listOf("a", "b", "c")))
        assertEquals(3, EvalMetrics.editDistance(listOf("a", "b", "c"), emptyList()))
        assertEquals(1, EvalMetrics.editDistance(listOf("a", "b", "c"), listOf("a", "b")))
        assertEquals(1, EvalMetrics.editDistance(listOf("a", "b"), listOf("a", "x")))
    }

    @Test
    fun `wer is zero for exact match and one half for one of two words wrong`() {
        assertEquals(0.0, EvalMetrics.wer("open spotify", "open spotify"), 1e-9)
        // "call rohan" vs "call nima": one substitution over two reference words.
        assertEquals(0.5, EvalMetrics.wer("call rohan", "call nima"), 1e-9)
    }

    @Test
    fun `wer guards empty reference`() {
        assertEquals(0.0, EvalMetrics.wer("", ""), 1e-9)
        assertEquals(1.0, EvalMetrics.wer("", "hello"), 1e-9)
    }

    @Test
    fun `cer counts character edits over reference characters`() {
        // "abc" vs "abd": 1 edit / 3 chars.
        assertEquals(1.0 / 3.0, EvalMetrics.cer("abc", "abd"), 1e-9)
        assertEquals(0.0, EvalMetrics.cer("abc", "abc"), 1e-9)
    }

    @Test
    fun `accumulator uses summed edits over summed reference length`() {
        val acc = EvalMetrics.Accumulator()
        acc.add("a b c", "a b")   // 1 edit, 3 ref words
        acc.add("d e", "d e f")   // 1 edit, 2 ref words
        assertEquals(2.0 / 5.0, acc.wordRate(), 1e-9)
        assertEquals(2, acc.utterances)
        // Chars: "abc"->"ab" 1/3, "de"->"def" 1/2 => 2 edits / 5 ref chars.
        assertEquals(2.0 / 5.0, acc.charRate(), 1e-9)
    }

    @Test
    fun `percentile uses nearest rank`() {
        val values = listOf(40.0, 10.0, 30.0, 20.0)
        assertEquals(20.0, EvalMetrics.percentile(values, 0.50), 1e-9)
        assertEquals(40.0, EvalMetrics.percentile(values, 0.95), 1e-9)
        assertTrue(EvalMetrics.percentile(emptyList(), 0.5).isNaN())
    }
}