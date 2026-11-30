package com.adam.assistant.core

/**
 * Pure HTTP-range / identity contract for resumable downloads (Task 9).
 *
 * A resumable GET is only safe if the bytes the server sends actually continue
 * the bytes we already have. The previous code only special-cased 416 and
 * accepted any 200/206; this turns "did the server honour our Range" — and
 * "is this even the file we asked for" — into one small, exhaustively tested
 * decision. `downloadToFile` and `resumableDownload` both route through it.
 */
sealed interface RangePlan {
    /** Write the body starting at [appendAt] (0 = overwrite the partial). */
    data class Proceed(val appendAt: Long) : RangePlan

    /** Discard the partial and GET again from byte 0. */
    data object Restart : RangePlan

    /** Hard failure — promote nothing. */
    data class Fail(val reason: String) : RangePlan
}

object HttpDownloadContract {

    /** Matches `bytes <from>-<to>/<total|*>`. */
    private val CONTENT_RANGE =
        Regex("""bytes\s+(\d+)-(\d+)/(\d+|\*)""", RegexOption.IGNORE_CASE)

    /**
     * @param status HTTP status code of the response
     * @param requestedFrom the byte offset we asked for (`Range: bytes=N-`), 0 if none
     * @param contentRange the `Content-Range` header value, or null if absent
     * @param contentLength `Content-Length` of this response, or -1 if unknown
     */
    fun plan(
        status: Int,
        requestedFrom: Long,
        contentRange: String?,
        contentLength: Long = -1L
    ): RangePlan {
        // 416: our cached partial is longer/stale than the file — start over.
        if (status == 416) return RangePlan.Restart

        if (status == 200) {
            // A server that ignores our Range returns the whole body: appending
            // it to the partial would corrupt the file, so overwrite from 0.
            return if (requestedFrom > 0L) RangePlan.Restart else RangePlan.Proceed(0L)
        }

        if (status == 206) {
            val match = contentRange?.let { CONTENT_RANGE.find(it.trim()) }
                ?: return RangePlan.Fail("206 without a parsable Content-Range")
            val from = match.groupValues[1].toLong()
            val to = match.groupValues[2].toLong()
            if (to < from) return RangePlan.Fail("Content-Range has to < from")
            if (from != requestedFrom) {
                // The server resumed from a different offset than we asked.
                return RangePlan.Restart
            }
            if (contentLength >= 0L && (to - from + 1L) != contentLength) {
                return RangePlan.Fail("Content-Range span != Content-Length")
            }
            return RangePlan.Proceed(from)
        }

        return RangePlan.Fail("HTTP $status")
    }

    /**
     * The `/total` part of a `Content-Range`, or null when it is absent or
     * `*`. Used for the final whole-file length check.
     */
    fun totalLength(contentRange: String?): Long? {
        val match = contentRange?.let { CONTENT_RANGE.find(it.trim()) } ?: return null
        val total = match.groupValues[3]
        return if (total == "*") null else total.toLongOrNull()
    }

    /**
     * True when a finished response body is internally consistent: either the
     * length was unknown (streaming), or exactly that many bytes arrived.
     */
    fun bodyComplete(received: Long, contentLength: Long): Boolean =
        contentLength < 0L || received == contentLength
}
