package com.adam.assistant.core

/**
 * Single funnel for anything written to logcat that could carry user data
 * (Task 8 item 7).
 *
 * Normal logs are allowed to contain ids, durations, versions, read results,
 * error classes, route outcomes and thermal categories. They must **never**
 * contain raw audio, transcripts, contact names or numbers, message bodies,
 * screen trees or app inventory. Free text that might carry any of those is
 * passed through [text] (or [count]) so the log keeps a measurable length
 * without the content itself.
 *
 * This is deliberately trivial so it is obviously safe and cheap: it is the
 * only place the "how much, never what" rule is implemented, and it is covered
 * by unit tests.
 */
object SafeLog {

    /** e.g. `<13 chars>` — never the text. Null is treated as empty. */
    fun text(value: String?): String = "<${value?.length ?: 0} chars>"

    /** e.g. `<3>` — for collection sizes / counts. */
    fun count(n: Int): String = "<$n>"
}
