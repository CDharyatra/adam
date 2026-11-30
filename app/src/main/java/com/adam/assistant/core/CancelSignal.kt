package com.adam.assistant.core

import java.util.concurrent.atomic.AtomicBoolean

/**
 * A single-shot, **per-job** cancellation token (Task 9).
 *
 * Provisioning previously used one instance-wide `canceled` flag, so cancelling
 * one job could bleed into the next (a fresh job had to reset a shared boolean,
 * and two overlapping jobs could cancel each other). Each job now owns a
 * [CancelSignal]; cancelling one can never silently cancel another.
 *
 * Pure (no Android) so the semantics are JVM-tested.
 */
class CancelSignal {

    private val cancelled = AtomicBoolean(false)

    val isCancelled: Boolean get() = cancelled.get()

    /** Idempotent: cancelling twice is safe and never un-cancels. */
    fun cancel() {
        cancelled.set(true)
    }
}
