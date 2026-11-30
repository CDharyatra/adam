package com.adam.assistant.diagnostics

import com.adam.assistant.core.AssistantCommand.Action
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class EvalCorpusTest {

    private val sample = listOf(
        "# id\taudio\treference\taction\ttarget\tparams",
        "c1\topen.wav\topen spotify\tOPEN_APP\tspotify\t-",
        "c2\tchat.wav\they how are you\tNONE\t-\t-",
        "c3\talarm.wav\tset alarm for seven\tSET_ALARM\t-\ttime=7:00",
        "c4\tmsg.wav\tsend a message to rohan saying hello\tSEND_MESSAGE\tnemo\tbody=hello",
        "",
        "# trailing comment"
    ).joinToString("\n")

    @Test
    fun `parses valid lines and skips comments and blanks`() {
        val clips = EvalCorpus.parse(sample)
        assertEquals(listOf("c1", "c2", "c3", "c4"), clips.map { it.id })
    }

    @Test
    fun `none maps to an abstention expectation`() {
        val clip = EvalCorpus.parse(sample).first { it.id == "c2" }
        assertNull(clip.expectedAction)
        assertNull(clip.expectedTarget)
        assertTrue(clip.expectedParams.isEmpty())
    }

    @Test
    fun `action target and params are parsed`() {
        val clips = EvalCorpus.parse(sample)
        val alarm = clips.first { it.id == "c3" }
        assertEquals(Action.SET_ALARM, alarm.expectedAction)
        assertNull(alarm.expectedTarget)
        assertEquals(mapOf("time" to "7:00"), alarm.expectedParams)

        val msg = clips.first { it.id == "c4" }
        assertEquals(Action.SEND_MESSAGE, msg.expectedAction)
        assertEquals("rohan", msg.expectedTarget)
        assertEquals("hello", msg.expectedParams["body"])
    }

    @Test
    fun `toCases projects reference and expectations`() {
        val cases = EvalCorpus.toCases(EvalCorpus.parse(sample))
        assertEquals(4, cases.size)
        val c3 = cases.first { it.id == "c3" }
        assertEquals("set alarm for seven", c3.reference)
        assertEquals(Action.SET_ALARM, c3.expectedAction)
        assertEquals("7:00", c3.expectedParams["time"])
    }

    @Test(expected = EvalCorpus.CorpusFormatException::class)
    fun `duplicate ids are rejected`() {
        EvalCorpus.parse("a\tx.wav\thi\tNONE\t-\t-\na\ty.wav\thi\tNONE\t-\t-")
    }

    @Test(expected = EvalCorpus.CorpusFormatException::class)
    fun `unknown action names are rejected rather than silently passing`() {
        EvalCorpus.parse("a\tx.wav\thi\tFLY_TO_MOON\t-\t-")
    }

    @Test(expected = EvalCorpus.CorpusFormatException::class)
    fun `too few fields are rejected`() {
        EvalCorpus.parse("a\tx.wav")
    }

    @Test
    fun `params may be omitted or empty`() {
        val clips = EvalCorpus.parse("a\tx.wav\topen spotify\tOPEN_APP\tspotify")
        assertEquals(1, clips.size)
        assertTrue(clips[0].expectedParams.isEmpty())
    }
}