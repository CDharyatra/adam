package com.adam.assistant.executor

import com.adam.assistant.core.AssistantCommand
import com.adam.assistant.core.ConsentCheck
import com.adam.assistant.core.ConsentRules
import com.adam.assistant.core.ValidatedPlan
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

class CommandExecutorActionPort(
    private val executor: CommandExecutor,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000L }
) : ActionPort {

    override suspend fun execute(plan: ValidatedPlan): ActionResult {
        currentCoroutineContext().ensureActive()
        when (val consent = ConsentRules.verify(plan, nowMs())) {
            is ConsentCheck.Denied -> return ActionResult.Failed("blocked: ${consent.reason}")
            ConsentCheck.Allowed -> Unit
        }
        val detail = executor.execute(plan)
        currentCoroutineContext().ensureActive()
        return CommandResultMapper.map(plan, detail)
    }
}

/** Maps adapter details with success allowlists, never a failure blacklist. */
internal object CommandResultMapper {

    fun map(plan: ValidatedPlan, detail: String): ActionResult {
        if (detail.startsWith("Blocked:")) {
            return ActionResult.Failed(detail.removePrefix("Blocked:").trim())
        }
        val action = plan.command.action
        return when (action) {
            AssistantCommand.Action.SEND_MESSAGE -> {
                if (detail.startsWith("I opened ") &&
                    detail.contains("draft", ignoreCase = true) &&
                    detail.contains("press send yourself", ignoreCase = true)
                ) {
                    ActionResult.DraftOpened(
                        app = plan.command.params["app"] ?: defaultApp(action),
                        recipient = recipient(plan),
                        body = plan.command.params["body"]
                    )
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.SEND_EMAIL -> {
                if (detail.startsWith("Composing email to ")) {
                    ActionResult.DraftOpened(
                        app = plan.command.params["app"] ?: defaultApp(action),
                        recipient = recipient(plan),
                        body = plan.command.params["body"]
                    )
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.MAKE_CALL -> {
                // Direct call dispatch only; never claim the call connected.
                if (detail.startsWith("Calling ")) {
                    ActionResult.OutcomeUnknown(detail)
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.SET_ALARM,
            AssistantCommand.Action.SET_TIMER -> {
                if (detail.startsWith("Alarm request sent for ") ||
                    detail.startsWith("Timer request sent for ")
                ) {
                    ActionResult.OutcomeUnknown(detail)
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.ADD_CALENDAR_EVENT -> {
                if (detail.startsWith("Saved calendar event: ")) {
                    ActionResult.ObservedComplete(detail)
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.PLAY_MUSIC -> {
                if (detail.startsWith("Searching ") ||
                    (detail.startsWith("Opening ") && detail.contains(" to search "))
                ) {
                    ActionResult.SearchOpened(
                        app = plan.command.params["app"] ?: defaultApp(action),
                        query = plan.command.target
                    )
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.SEARCH_WEB -> {
                if (detail.startsWith("Searching the web for ") ||
                    detail.startsWith("Opening https://www.google.com/search")
                ) {
                    ActionResult.SearchOpened(defaultApp(action), plan.command.target)
                } else {
                    ActionResult.Failed(detail)
                }
            }

            AssistantCommand.Action.OPEN_APP,
            AssistantCommand.Action.OPEN_SETTINGS,
            AssistantCommand.Action.OPEN_URL,
            AssistantCommand.Action.NAVIGATE,
            AssistantCommand.Action.TAKE_PHOTO -> {
                if (detail.startsWith("Opening ")) {
                    ActionResult.LaunchRequested(
                        plan.command.target.ifBlank {
                            plan.command.params["app"] ?: defaultApp(action)
                        }
                    )
                } else {
                    ActionResult.Failed(detail)
                }
            }

            else -> ActionResult.OutcomeUnknown(detail)
        }
    }

    private fun recipient(plan: ValidatedPlan): String? =
        plan.recipient?.displayName ?: plan.command.target.takeIf { it.isNotBlank() }

    private fun defaultApp(action: AssistantCommand.Action): String = when (action) {
        AssistantCommand.Action.SEND_MESSAGE -> "Messages"
        AssistantCommand.Action.SEND_EMAIL -> "Email"
        AssistantCommand.Action.MAKE_CALL -> "Dialer"
        AssistantCommand.Action.PLAY_MUSIC -> "Spotify"
        AssistantCommand.Action.SEARCH_WEB -> "Browser"
        AssistantCommand.Action.OPEN_APP,
        AssistantCommand.Action.OPEN_SETTINGS -> "Settings"
        AssistantCommand.Action.OPEN_URL -> "Browser"
        AssistantCommand.Action.NAVIGATE -> "Maps"
        AssistantCommand.Action.TAKE_PHOTO -> "Camera"
        else -> action.name.lowercase().replace('_', ' ')
    }
}
