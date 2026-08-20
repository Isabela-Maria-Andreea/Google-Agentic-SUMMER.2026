"""Day 3, Part 4 — callbacks: observation and guardrails.

Callbacks are hooks around the agent loop. Two lessons today:

- before_tool_callback  → SEE everything the agent does (logging / observability)
- before_model_callback → STOP things before they reach the model (guardrails)

Return None  → proceed normally.
Return a value → REPLACE that step's result (skip the tool / skip the model).
"""

import time
from typing import Any, Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools import ToolContext
from google.adk.tools.base_tool import BaseTool
from google.genai import types


def log_tool_calls(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext
) -> Optional[dict]:
    """Prints every tool call to the terminal running `adk web`.

    Poor-man's observability — but this exact hook is where real deployments
    attach metrics, audit logs, and cost tracking.
    """
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] 🔧 {tool_context.agent_name} → {tool.name}({args})")
    return None  # never blocks — observation only


def refund_guardrail(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Playfield policy: the agent must NOT handle refunds or payments —
    a human teammate does. Intercept those requests before the model sees them.
    """
    last_user_text = None
    for content in reversed(llm_request.contents):
        if content.role == "user":
            for part in content.parts:
                if part.text:
                    last_user_text = part.text
                    break
            if last_user_text is not None:
                break

    if last_user_text and any(word in last_user_text.lower() for word in REFUND_WORDS):
        callback_context.state["temp:refund_blocked"] = True
        return LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part(text=POLICY_ANSWER)],
            )
        )

    return None


REFUND_WORDS = ["refund", "money back", "chargeback", "rambursare"]

POLICY_ANSWER = (
    "I can't help with refunds or payments — that's handled by a human on the "
    "Playfield support team (support@playfield.example). I'm happy to help with "
    "anything about the games or their reviews!"
)