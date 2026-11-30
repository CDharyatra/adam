package com.adam.assistant.diagnostics

import org.junit.Assert.assertEquals
import org.junit.Test

class ReplayDecoderTest {

    /**
     * Emits a final every [emitEvery] chunks; the EOF flush repeats the last
     * segment, which is the duplication risk the decoder must collapse.
     */
    private class FakeRecognizer(
        private val emitEvery: Int,
        private val segmentPrefix: String = "seg"
    ) : StreamingRecognizer {
        private var chunk = 0
        private var lastSegment = ""
        var closed = false
            private set

        override fun acceptWaveform(samples: ShortArray, length: Int): Boolean {
            chunk++
            if (emitEvery > 0 && chunk % emitEvery == 0) {
                lastSegment = "$segmentPrefix$chunk"
                return true
            }
            return false
        }

        override fun resultJson() = "{\"text\":\"$lastSegment\"}"

        override fun finalResultJson() = "{\"text\":\"$lastSegment\"}"

        override fun close() { closed = true }
    }

    @Test
    fun accumulatesFinalsAndFlushesEofWithoutDuplication() {
        // 5 frames of 400 samples; a final is produced on frames 2 and 5.
        val samples = ShortArray(2_000) { 1 }
        val rec = FakeRecognizer(emitEvery = 2)
        val finals = ReplayDecoder.decode(rec, samples, frameSize = 400)
        // Frames 2,4 produce finals; the EOF flush repeats segment "seg4".
        assertEquals(listOf("seg2", "seg4"), finals)
    }

    @Test
    fun eofOnlyRecognizerStillYieldsOneFinal() {
        val rec = object : StreamingRecognizer {
            override fun acceptWaveform(samples: ShortArray, length: Int): Boolean = false
            override fun resultJson() = ""
            override fun finalResultJson() = "{\"text\":\"hello\"}"
            override fun close() {}
        }
        val finals = ReplayDecoder.decode(rec, ShortArray(800), frameSize = 400)
        assertEquals(listOf("hello"), finals)
    }

    @Test
    fun emptyInputStillFlushesOnce() {
        val samples = ShortArray(0)
        val rec = FakeRecognizer(emitEvery = 0)
        val finals = ReplayDecoder.decode(rec, samples, frameSize = 400)
        assertEquals(0, finals.size) // nothing recognised, no spurious final
    }

    @Test
    fun textJoinsFinals() {
        val rec = FakeRecognizer(emitEvery = 1, segmentPrefix = "w")
        val text = ReplayDecoder.decodeText(rec, ShortArray(1_200), frameSize = 400)
        assertEquals("w1 w2 w3", text)
    }

    @Test
    fun malformedJsonIsIgnored() {
        val rec = object : StreamingRecognizer {
            private var n = 0
            override fun acceptWaveform(samples: ShortArray, length: Int): Boolean {
                n++; return true
            }
            override fun resultJson() = "not json"
            override fun finalResultJson() = "{\"text\":\"\"}"
            override fun close() {}
        }
        val finals = ReplayDecoder.decode(rec, ShortArray(400), frameSize = 400)
        assertEquals(0, finals.size)
    }

    @Test
    fun repeatedDecodeIsIdentical() {
        val samples = ShortArray(2_000) { 1 }
        val first = ReplayDecoder.decode(FakeRecognizer(emitEvery = 2), samples, frameSize = 400)
        val second = ReplayDecoder.decode(FakeRecognizer(emitEvery = 2), samples, frameSize = 400)
        assertEquals(first, second)
    }

    @Test
    fun unitSizeReadsCompleteAndAccumulate() {
        // "Short reads": one sample per accept. The decoder must still reach the
        // end and accumulate every final rather than dropping or duplicating.
        val samples = ShortArray(800) { 1 }
        val finals = ReplayDecoder.decode(FakeRecognizer(emitEvery = 2), samples, frameSize = 1)
        assertEquals(400, finals.size)
        assertEquals("seg2", finals.first())
        assertEquals("seg800", finals.last())
    }
}
