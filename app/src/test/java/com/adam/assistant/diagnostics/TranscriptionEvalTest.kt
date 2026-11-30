package com.adam.assistant.diagnostics

import com.adam.assistant.core.AssistantCommand.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TranscriptionEvalTest {

    private fun case(
        id: String,
        ref: String,
        action: Action?,
        target: String? = null,
        params: Map<String, String> = emptyMap()
    ) = TranscriptionEval.Case(id, ref, action, target, params)

    private fun pred(
        id: String,
        hyp: String,
        action: Action?,
        target: String = "",
        params: Map<String, String> = emptyMap()
    ) = TranscriptionEval.Prediction(id, hyp, action, target, params)

    private fun corpus() = listOf(
        case("c1", "open spotify", Action.OPEN_APP, target = "spotify"),
        case("c2", "hey how are you", null),
        case("c3", "call rohan", Action.MAKE_CALL, target = "rohan"),
        case("c4", "thanks", null),
        case("c5", "set alarm for seven", Action.SET_ALARM, params = mapOf("time" to "7:00"))
    )

    private fun predictions() = mapOf(
        "c1" to pred("c1", "open spotify", Action.OPEN_APP, target = "Spotify"),
        "c2" to pred("c2", "hey how are you", null),
        "c3" to pred("c3", "call neemo", null),
        "c4" to pred("c4", "thanks", Action.OPEN_APP, target = "app"),
        "c5" to pred("c5", "set alarm for seven", Action.SET_ALARM, params = mapOf("time" to "7:00"))
    )

    @Test
    fun `intent exactness counts action agreement`() {
        val s = TranscriptionEval.score(corpus(), predictions())
        // c1 T, c2 T, c3 F (missed), c4 F (false actionable), c5 T => 3/5.
        assertEquals(0.6, s.intentExact, 1e-9)
    }

    @Test
    fun `entity exactness is target and param subset over action cases`() {
        val s = TranscriptionEval.score(corpus(), predictions())
        // c1 target matches (case-insensitive), c3 target missing, c5 param matches.
        assertEquals(2.0 / 3.0, s.entityExact, 1e-9)
    }

    @Test
    fun `abstention and failure directions are counted separately`() {
        val s = TranscriptionEval.score(corpus(), predictions())
        assertEquals(2, s.abstentionCases)          // c2, c4
        assertEquals(0.5, s.abstentionCorrect, 1e-9) // c2 only
        assertEquals(1, s.falseActionableNegatives)  // c4
        assertEquals(1, s.missedActions)             // c3
    }

    @Test
    fun `per-case flags and error rates are right`() {
        val s = TranscriptionEval.score(corpus(), predictions())
        val byId = s.results.associateBy { it.id }
        assertTrue(byId.getValue("c1").intentCorrect)
        assertTrue(byId.getValue("c1").entityCorrect == true)
        assertEquals(0.0, byId.getValue("c1").wer, 1e-9)

        assertNull(byId.getValue("c2").entityCorrect) // no-action case: N/A
        assertTrue(byId.getValue("c2").intentCorrect)

        assertTrue(byId.getValue("c3").missedAction)
        assertFalse(byId.getValue("c3").entityCorrect == true)

        assertTrue(byId.getValue("c4").falseActionableNegative)
        assertTrue(byId.getValue("c4").entityCorrect == null)

        assertEquals(0.5, byId.getValue("c3").wer, 1e-9) // "call rohan" vs "call neemo"
    }

    @Test
    fun `summary exposes corpus error rates`() {
        val s = TranscriptionEval.score(corpus(), predictions())
        assertEquals(5, s.cases)
        assertTrue(s.corpusWer >= 0.0)
        assertTrue(s.corpusCer >= 0.0)
        assertEquals(5, s.results.size)
    }

    @Test
    fun `perfect predictions yield perfect summary`() {
        val cases = listOf(
            case("a", "open spotify", Action.OPEN_APP, target = "spotify"),
            case("b", "good morning", null)
        )
        val preds = mapOf(
            "a" to pred("a", "open spotify", Action.OPEN_APP, target = "spotify"),
            "b" to pred("b", "good morning", null)
        )
        val s = TranscriptionEval.score(cases, preds)
        assertEquals(1.0, s.intentExact, 1e-9)
        assertEquals(1.0, s.entityExact, 1e-9)
        assertEquals(1.0, s.abstentionCorrect, 1e-9)
        assertEquals(0, s.falseActionableNegatives)
        assertEquals(0, s.missedActions)
        assertEquals(0.0, s.corpusWer, 1e-9)
    }
}