package com.adam.assistant.stt

import kotlinx.coroutines.sync.Mutex
import java.util.concurrent.atomic.AtomicInteger

/**
 * Process-wide single audio owner (Tasks 7 and 8).
 *
 * Exactly one `AudioRecord` may exist per process, whichever component opened
 * it — the voice pipeline ([SttEngine]) or the diagnostics capture
 * ([com.adam.assistant.diagnostics.DiagnosticsCapture]). Serialising here,
 * rather than on a per-engine field, is what makes the diagnostics path part of
 * the one app-owned capture path: a diagnostic clip can never overlap a live
 * listen, and the live-recorder counter stays meaningful across both.
 */
object AudioOwner {

    val mutex = Mutex()

    /** Live `AudioRecord` count; logcat must never show more than one at once. */
    val liveRecorders = AtomicInteger(0)
}
