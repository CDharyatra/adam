package com.adam.assistant.executor

import com.adam.assistant.core.AssistantCommand
import com.adam.assistant.core.CommandMode
import com.adam.assistant.core.MatchSource
import com.adam.assistant.core.ValidatedPlan
import org.junit.Assert.assertTrue
import org.junit.Test

class CommandResultMapperTest {

    private fun plan(
        action: AssistantCommand.Action,
        target: String = "Spotify",
        params: Map<String, String> = emptyMap()
    ) = ValidatedPlan(
        planId = "p1",
        revision = 1,
        command = AssistantCommand(action, target, params = params),
        mode = CommandMode.EXECUTE,
        source = MatchSource.EXPLICIT
    )

    @Test
    fun messageFailuresNeverBecomeDraftOpened() {
        val p = plan(
            AssistantCommand.Action.SEND_MESSAGE,
            target = "Test",
            params = mapOf("app" to "WhatsApp", "body" to "hello")
        )
        val failures = listOf(
            "Please enable Adam's Accessibility Service in Settings.",
            "No message body provided.",
            "WhatsApp is not installed or cannot open message drafts.",
            "Couldn't open WhatsApp for that number.",
            "I can prepare message drafts only in WhatsApp or Messages right now."
        )
        failures.forEach { detail ->
            assertTrue(detail, CommandResultMapper.map(p, detail) is ActionResult.Failed)
        }
    }

    @Test
    fun onlyObservedDraftHandoffMapsToDraftOpened() {
        val p = plan(
            AssistantCommand.Action.SEND_MESSAGE,
            target = "Test",
            params = mapOf("app" to "WhatsApp", "body" to "hello")
        )
        val detail = "I opened WhatsApp for Test. If a chat opened, your " +
            "draft is prefilled; nothing is sent until you press send yourself."
        assertTrue(CommandResultMapper.map(p, detail) is ActionResult.DraftOpened)
    }

    @Test
    fun launchAndSearchDenialsStayFailures() {
        val open = plan(AssistantCommand.Action.OPEN_APP)
        assertTrue(
            CommandResultMapper.map(open, "Could not open Spotify. Android denied the launch.")
                is ActionResult.Failed
        )
        assertTrue(CommandResultMapper.map(open, "Opening Spotify.") is ActionResult.LaunchRequested)

        val music = plan(AssistantCommand.Action.PLAY_MUSIC, target = "pizza")
        assertTrue(CommandResultMapper.map(music, "Spotify isn't installed.") is ActionResult.Failed)
        assertTrue(
            CommandResultMapper.map(
                music,
                "Searching \"pizza\" on Spotify — pick a track to play it."
            ) is ActionResult.SearchOpened
        )
    }

    @Test
    fun directCallAndCalendarUseStrictDetailAllowlists() {
        val call = plan(AssistantCommand.Action.MAKE_CALL, target = "+15550100000")
        assertTrue(
            CommandResultMapper.map(
                call,
                "I need phone-call permission before I can call Adam."
            ) is ActionResult.Failed
        )
        assertTrue(
            CommandResultMapper.map(call, "Calling Adam. If your phone asks again, confirm the call.")
                is ActionResult.OutcomeUnknown
        )

        val event = plan(AssistantCommand.Action.ADD_CALENDAR_EVENT, target = "Dentist")
        assertTrue(
            CommandResultMapper.map(event, "When should the event start? Tell me a date and time.")
                is ActionResult.Failed
        )
        assertTrue(
            CommandResultMapper.map(event, "Saved calendar event: Dentist at Nov 25, 10:00.")
                is ActionResult.ObservedComplete
        )
    }
}
