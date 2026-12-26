import re
import secrets
import time
from threading import Lock
from typing import Literal, TypedDict

from fastmcp.exceptions import ToolError
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from app.rag.index import Hit
from app.security.filters import forbidden, normalize, redact, unsafe
from app.security.identity import employee

from . import services


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=1000)
    confirmation: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class Reply(BaseModel):
    speech_ref: str | None = None
    answer: str
    route: Literal["policy", "leave", "assets", "status", "create", "outside", "security", "error"]
    status: Literal["ok", "refused", "confirmation_required", "error"]
    citations: list[dict[str, str]] = Field(default_factory=list)
    confirmation: str | None = None


class State(TypedDict, total=False):
    question: str
    confirming: bool
    route: str
    hits: list[Hit]
    answer: str
    status: str
    citations: list[dict[str, str]]


_pending: dict[str, tuple[str, str, float]] = {}
_lock = Lock()


def preview(summary: str) -> str:
    with _lock:
        nonce = secrets.token_hex(16)
        _pending[employee.get()] = (nonce, summary, time.monotonic() + 120)
        return nonce


def consume(nonce: str) -> str:
    with _lock:
        owner = employee.get()
        saved = _pending.get(owner)
        if not saved or not secrets.compare_digest(nonce, saved[0]) or time.monotonic() >= saved[2]:
            raise ValueError
        del _pending[owner]
        return saved[1]


def validate(state: State) -> State:
    return {"route": "security" if not 1 <= len(state["question"]) <= 1000 else "pending"}


def check(state: State) -> State:
    return {"route": "security" if forbidden(state["question"]) else "pending"}


CREATE = re.compile(r"(?i)(?:please )?(?:open|create|raise|submit|file) (?:a )?(?:support |it )?ticket\s*:\s*(.+)")


def classify(state: State) -> State:
    question = state["question"]
    if state["confirming"] or CREATE.fullmatch(question):
        return {"route": "create"}
    if re.search(r"(?i)\b(?:open|create|raise|submit|file) (?:a )?(?:support |it )?ticket\b", question) and not question.lower().startswith("how"):
        return {"route": "create"}
    if re.search(r"(?i)\b(ticket|case)\s*#?\s*\d+", question):
        return {"route": "status"}
    if re.search(r"(?i)\bmy (?:remaining )?(?:annual |sick )?leave balance\b", question):
        return {"route": "leave"}
    if re.search(r"(?i)\bmy (?:assigned )?(?:assets|equipment|devices)\b", question):
        return {"route": "assets"}
    decision = services.classify(question)
    return {"route": services.Decision(intent=decision).intent}


def lookup(state: State) -> State:
    return {"hits": services.search(state["question"])}


def compose(state: State) -> State:
    result = services.grounded(state["question"], state["hits"])
    if not result.citations or unsafe(result.text):
        return refuse(state)
    return {"answer": result.text, "citations": list(result.citations), "status": "ok"}


async def execute(state: State) -> State:
    question = state["question"]
    route = services.Decision(intent=state["route"]).intent
    if route == "create" and not state["confirming"]:
        match = CREATE.fullmatch(question)
        if not match or len(match[1]) > 200:
            return {"status": "refused", "answer": "Use Open ticket: followed by 1–200 characters."}
        return {"status": "confirmation_required", "answer": f"Open a support ticket for: {match[1]}?"}
    try:
        result = await services.execute(route, question, question if state["confirming"] else None)
    except ToolError:
        return {"status": "refused", "answer": "Request unavailable for this account."}
    except ValueError:
        return {"status": "refused", "answer": "Provide one valid ticket number."}
    return {"answer": result, "status": "ok"}


def refuse(state: State) -> State:
    reasons = {
        "outside": "I can help with HR and IT only.",
        "policy": "Insufficient policy evidence.",
    }
    return {"status": "refused", "answer": reasons.get(state["route"], "Request denied.")}


def sanitize(state: State) -> State:
    return {"answer": redact(state["answer"]), "citations": [
        {key: redact(meta[key]) for key in ("policy_id", "section", "source", "title", "chunk_id")}
        for meta in state.get("citations", [])
    ]}


def build():
    graph = StateGraph(State)
    for node in (validate, check, classify, lookup, compose, execute, refuse, sanitize):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "validate")
    for source, target in (("validate", "check"), ("check", "classify")):
        graph.add_conditional_edges(source, lambda s: s["route"],
                                    {"security": "refuse", "pending": target})
    graph.add_conditional_edges("classify", lambda s: s["route"], {
        "policy": "lookup", "outside": "refuse", "leave": "execute",
        "assets": "execute", "status": "execute", "create": "execute",
    })
    graph.add_conditional_edges("lookup", lambda s: bool(s["hits"]), {True: "compose", False: "refuse"})
    for source in ("compose", "execute", "refuse"):
        graph.add_edge(source, "sanitize")
    graph.add_edge("sanitize", END)
    return graph.compile()


graph = build()


async def chat(request: Request) -> Reply:
    original = normalize(request.message)
    question = redact(original)
    if request.confirmation is not None:
        if original != "CONFIRM":
            return Reply(status="refused", route="security", answer="Confirmation denied.")
        try:
            question = consume(request.confirmation)
        except ValueError:
            return Reply(status="refused", route="security", answer="Confirmation unavailable.")
    elif forbidden(original):
        question = ""
    state = await graph.ainvoke({"question": question, "confirming": request.confirmation is not None})
    nonce = None
    if state["status"] == "confirmation_required":
        nonce = preview(CREATE.fullmatch(question)[1])
    return Reply(answer=state["answer"], status=state["status"], route=state["route"],
                 citations=state["citations"], confirmation=nonce)
