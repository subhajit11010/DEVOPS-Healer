"""
Module 3: AI Reasoning Layer, implemented as a LangGraph state graph.

"""
import json
import logging
from typing import TypedDict, Optional
from openai import OpenAI
# from google.genai import types
import os
from langgraph.graph import StateGraph, END

from app.core.config import settings
from app.models.models import ErrorType, ActionType

logger = logging.getLogger(__name__)


class AgentState(TypedDict, total=False):
    service_name: str
    error_message: str
    stack_trace: Optional[str]
    affected_endpoint: Optional[str]
    recent_deployments: list[dict]   # [{commit_sha, author, message, deployed_at}]
    error_type: str
    hypothesis: str
    confidence: int
    contributing_commit_sha: Optional[str]
    recommended_action_type: str
    action_rationale: str
    trace: list[dict]                # accumulated step-by-step trace for audit


def _record(state: AgentState, node: str, output: dict) -> None:
    state.setdefault("trace", []).append({"node": node, "output": output})


def classify_error(state: AgentState) -> AgentState:
    msg = (state.get("error_message") or "").lower()
    stack = (state.get("stack_trace") or "").lower()
    text = f"{msg} {stack}"

    if "out of memory" in text or "memoryerror" in text or "oom" in text:
        error_type = ErrorType.MEMORY_LEAK
    elif "connection refused" in text and "db" in text or "database" in text:
        error_type = ErrorType.DB_CONNECTION_FAILURE
    elif "timeout" in text and "api" in text:
        error_type = ErrorType.API_TIMEOUT
    elif "crashloopbackoff" in text or "container" in text and "crash" in text:
        error_type = ErrorType.CONTAINER_CRASH
    elif "no space left" in text or "disk" in text:
        error_type = ErrorType.DISK_SPACE
    elif "500" in text or "internal server error" in text:
        error_type = ErrorType.SERVER_500
    elif "deploy" in text and ("fail" in text or "error" in text):
        error_type = ErrorType.DEPLOYMENT_FAILURE
    else:
        error_type = ErrorType.UNKNOWN

    state["error_type"] = error_type.value
    _record(state, "classify_error", {"error_type": error_type.value})
    return state


def fetch_git_context(state: AgentState) -> AgentState:
    # recent_deployments is populated by the caller (services/orchestrator.py) before
    # invoking the graph, via services/git_analyzer.get_recent_deployments. This node
    # just selects the most-likely-relevant commit for the reasoning step below.
    deployments = state.get("recent_deployments", [])
    suspect = deployments[0] if deployments else None
    state["contributing_commit_sha"] = suspect["commit_sha"] if suspect else None
    _record(state, "fetch_git_context", {"suspect_commit": suspect})
    return state


def reason_about_cause(state: AgentState) -> AgentState:
    hypothesis, confidence = _call_llm(state)
    state["hypothesis"] = hypothesis
    state["confidence"] = confidence
    _record(state, "reason_about_cause", {"hypothesis": hypothesis, "confidence": confidence})
    return state


def recommend_action(state: AgentState) -> AgentState:
    error_type = state.get("error_type")
    deployed_recently = bool(state.get("recent_deployments"))

    mapping = {
        ErrorType.MEMORY_LEAK.value: (ActionType.RESTART_CONTAINER, "Memory leak detected; restart releases the leaked memory while a permanent fix is developed."),
        ErrorType.DB_CONNECTION_FAILURE.value: (ActionType.RESTART_CONTAINER, "Connection pool likely exhausted or stale; restart re-establishes DB connections."),
        ErrorType.CONTAINER_CRASH.value: (ActionType.RESTART_CONTAINER, "Container crash loop; restart with fresh state."),
        ErrorType.API_TIMEOUT.value: (ActionType.SCALE_SERVICE, "Timeouts suggest the service is under-provisioned for current load; recommend scaling out."),
        ErrorType.DISK_SPACE.value: (ActionType.CLEAR_CACHE, "Disk usage issue; clearing cache/temp artifacts is the lowest-risk first step."),
        ErrorType.DEPLOYMENT_FAILURE.value: (ActionType.ROLLBACK_DEPLOYMENT, "Deployment failure correlates with a recent release; rollback to last known-good commit."),
        ErrorType.SERVER_500.value: (ActionType.NOTIFY_ENGINEER, "Generic server error without a clear automated remediation; escalate to an engineer."),
    }

    if error_type == ErrorType.SERVER_500.value and deployed_recently:
        action_type, rationale = ActionType.ROLLBACK_DEPLOYMENT, (
            "500 errors correlating with a deployment in the last 24h; rollback is the safest first action."
        )
    else:
        action_type, rationale = mapping.get(
            error_type, (ActionType.NOTIFY_ENGINEER, "Unrecognized error pattern; defaulting to human escalation.")
        )

    state["recommended_action_type"] = action_type.value
    state["action_rationale"] = rationale
    _record(state, "recommend_action", {"action_type": action_type.value, "rationale": rationale})
    return state


def _call_llm(state: AgentState) -> tuple[str, int]:
    """
    Returns (hypothesis, confidence 0-100).

    Real mode: calls Claude with log + git context and asks for a structured
    hypothesis. Mock mode (no ANTHROPIC_API_KEY): deterministic rule-based summary,
    so `pytest` and local dev work without credentials.
    """
    if settings.ANTHROPIC_API_KEY:
        return _call_llm_real(state)
    return _call_llm_mock(state)


_SYSTEM_PROMPT = """You are a DevOps incident triage assistant embedded in an automated
root-cause-analysis pipeline. You will be given structured evidence about a production
incident: the error/log data and the recent deployment/commit history for the affected
service. Your job is ONLY to produce a root cause hypothesis and a confidence score --
you do not decide or perform any remediation action; that is handled by a separate,
human-gated system.

Respond with ONLY a single JSON object, no prose before or after, no markdown code
fences, matching exactly this shape:
{"hypothesis": "<1-3 sentence root cause hypothesis, specific to the evidence given>", "confidence": <integer 0-100>}

Calibration guidance:
- 80-100: the log evidence and a specific recent commit/deploy strongly and directly explain the symptom
- 50-79: a plausible link exists (e.g. timing correlation) but isn't conclusive
- 20-49: only generic/circumstantial evidence; mostly a guess at the error category
- 0-19: essentially no usable evidence
"""


def build_root_cause_prompt(state: "AgentState") -> str:
    deployments = state.get("recent_deployments", [])
    deploy_lines = "\n".join(
        f"  - commit {d.get('commit_sha')} by {d.get('author')} at {d.get('deployed_at')}: "
        f"{d.get('message')}"
        for d in deployments
    ) or "  (no deployments found in the lookback window)"

    return f"""Service: {state.get('service_name')}
Classified error type: {state.get('error_type')}

Error message:
{state.get('error_message') or '(none provided)'}

Stack trace:
{state.get('stack_trace') or '(none provided)'}

Affected endpoint: {state.get('affected_endpoint') or '(unknown)'}

Recent deployments/commits for this service:
{deploy_lines}

Based on this evidence, return the JSON object described in your instructions."""


def _call_llm_real(state: AgentState) -> tuple[str, int]:
    """
    Calls Claude via the Anthropic API to produce a structured root-cause hypothesis.
    Falls back to the rule-based mock (rather than raising) on any API/parsing error,
    so a transient API outage degrades the pipeline instead of breaking it -- this
    mirrors the brief's emphasis on the agent staying reliable during incidents,
    which is exactly when third-party APIs are also more likely to be flaky.
    """
    try:
        from openai import OpenAI
    except ImportError:
        logger.warning("anthropic package not installed; falling back to mock root-cause reasoning.")
        return _call_llm_mock(state)

    try:
        client = OpenAI(
            base_url="https://router.huggingface.co/v1", api_key=settings.ANTHROPIC_API_KEY
        )
        prompt = build_root_cause_prompt(state)

        response = client.chat.completions.create(
            model=settings.ANTHROPIC_MODEL,
            # max_tokens=400,
            temperature = 0.2,
            messages=[
                {
                    "role": "system", 
                    "content": _SYSTEM_PROMPT
                },
                {
                    "role": "user", 
                    "content": prompt
                }
            ],
        )

        # text = "".join(block.text for block in response.choices[0].message.content if getattr(block, "type", None) == "text").strip()
        text = response.choices[0].message.content.strip()
        # Defensive: strip accidental markdown fences even though the prompt forbids them.
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):]

        parsed = json.loads(text)
        hypothesis = str(parsed["hypothesis"]).strip()
        confidence = int(parsed["confidence"])
        confidence = max(0, min(100, confidence))

        if not hypothesis:
            raise ValueError("Empty hypothesis returned by model")

        return hypothesis, confidence

    except Exception as exc:  # noqa: BLE001 -- this is an intentional outer safety net
        logger.warning("Anthropic root-cause call failed (%s); falling back to mock reasoning.", exc)
        return _call_llm_mock(state)


def _call_llm_mock(state: AgentState) -> tuple[str, int]:
    error_type = state.get("error_type", ErrorType.UNKNOWN.value)
    commit = state.get("contributing_commit_sha")
    service = state.get("service_name", "the service")

    if commit:
        hypothesis = (
            f"{service} is showing '{error_type}' symptoms shortly after commit {commit[:8]} "
            f"was deployed. The timing strongly suggests this change introduced the regression."
        )
        confidence = 72
    else:
        hypothesis = (
            f"{service} is showing '{error_type}' symptoms with no recent deployment found "
            f"in the lookback window; likely an infrastructure or external dependency issue "
            f"rather than a code regression."
        )
        confidence = 45

    return hypothesis, confidence


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("classify_error", classify_error)
    graph.add_node("fetch_git_context", fetch_git_context)
    graph.add_node("reason_about_cause", reason_about_cause)
    graph.add_node("recommend_action", recommend_action)

    graph.set_entry_point("classify_error")
    graph.add_edge("classify_error", "fetch_git_context")
    graph.add_edge("fetch_git_context", "reason_about_cause")
    graph.add_edge("reason_about_cause", "recommend_action")
    graph.add_edge("recommend_action", END)

    return graph.compile()


_compiled_graph = None


def run_root_cause_analysis(initial_state: AgentState) -> AgentState:
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
    return _compiled_graph.invoke(initial_state)
