"""Day-2B: the Day-2 pipeline as a LangGraph agent.

classify --(validity | legal)--> direct_refusal --> END
    | other
    v
retrieve --(role denied | restricted | nothing found)--> END
    | context found
    v
evidence -> answer -> guardrail --> END

The nodes only call the step functions of rag_engine_day2.py, so the graph and the plain
`ask_day2()` function behave the same.
"""
import operator
from typing import Annotated, Any, Dict, List, TypedDict

from langgraph.graph import StateGraph, START, END

import rag_engine_day2 as engine
from citation_utils import build_evidence_block
from query_classifier import classify_query


class AgentState(TypedDict, total=False):
    question: str
    user_role: str
    classification: Dict[str, Any]
    found: Dict[str, Any]
    context: str
    citations: List[Dict[str, Any]]
    llm_answer: str
    finish_reason: str
    response: Dict[str, Any]
    # `operator.add` makes LangGraph append each node's trace entries instead of replacing them
    trace: Annotated[List[Dict[str, Any]], operator.add]


def classify(state: AgentState) -> Dict[str, Any]:
    classification = classify_query(state["question"])
    return {
        "classification": classification,
        "trace": [{
            "node": "classify",
            "query_type": classification["query_type"],
            "target_content_types": classification["target_content_types"],
            "requires_human_review": classification["requires_human_review"],
        }],
    }


def direct_refusal(state: AgentState) -> Dict[str, Any]:
    response = engine.direct_refusal(state["classification"])
    return {"response": response,
            "trace": [{"node": "direct_refusal", "answer_type": response["answer_type"]}]}


def retrieve(state: AgentState) -> Dict[str, Any]:
    stop = engine.check_role(state["user_role"])
    if stop:
        return {"response": stop,
                "trace": [{"node": "retrieve", "result": "role has no access, search skipped"}]}

    found = engine.retrieve(state["question"], user_role=state["user_role"],
                            classification=state["classification"])
    stop = engine.gate_retrieval(found)

    # The trace must not leak restricted sources: for a blocked match it only says that one exists.
    entry = {
        "node": "retrieve",
        "retrieved": [{"chunk_id": r.payload["chunk_id"], "score": round(r.score, 4)} for r in found["results"]],
        "restricted_match": found["blocked"] is not None,
        "routing_fallback": found["routing_fallback"],
    }
    update: Dict[str, Any] = {"found": found, "trace": [entry]}
    if stop:
        update["response"] = stop
    return update


def evidence(state: AgentState) -> Dict[str, Any]:
    context, citations = engine.build_context(state["found"]["results"])
    return {"context": context, "citations": citations,
            "trace": [{"node": "evidence", "sources": [c["chunk_id"] for c in citations]}]}


def answer(state: AgentState) -> Dict[str, Any]:
    text, finish_reason = engine.ask_llm(state["question"], state["context"])
    return {"llm_answer": text, "finish_reason": finish_reason,
            "trace": [{"node": "answer", "finish_reason": finish_reason, "answer_chars": len(text)}]}


def guardrail(state: AgentState) -> Dict[str, Any]:
    response = engine.finalize_answer(
        state["classification"], state["llm_answer"], state["finish_reason"],
        state["citations"], state["found"]["routing_fallback"])
    return {"response": response,
            "trace": [{"node": "guardrail", "answer_type": response["answer_type"],
                       "cited": [c["chunk_id"] for c in response["citations"]]}]}


def route_after_classify(state: AgentState) -> str:
    return "direct_refusal" if state["classification"]["direct_refusal"] else "retrieve"


def route_after_retrieve(state: AgentState) -> str:
    return "end" if state.get("response") else "evidence"


def build_graph():
    graph = StateGraph(AgentState)
    for name, fn in [("classify", classify), ("direct_refusal", direct_refusal), ("retrieve", retrieve),
                     ("evidence", evidence), ("answer", answer), ("guardrail", guardrail)]:
        graph.add_node(name, fn)

    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", route_after_classify,
                                {"direct_refusal": "direct_refusal", "retrieve": "retrieve"})
    graph.add_edge("direct_refusal", END)
    graph.add_conditional_edges("retrieve", route_after_retrieve, {"end": END, "evidence": "evidence"})
    graph.add_edge("evidence", "answer")
    graph.add_edge("answer", "guardrail")
    graph.add_edge("guardrail", END)
    return graph.compile()


agent_graph = build_graph()


def ask_agent(question: str, role: str = "employee",
              include_trace: bool = True, include_context: bool = False) -> Dict[str, Any]:
    state = agent_graph.invoke({"question": question, "user_role": role, "trace": []})

    response = state["response"]
    found = state.get("found")
    retrieved_ids = [r.payload["chunk_id"] for r in found["results"]] if found else []

    return {
        "answer": response["answer"],
        "answer_type": response["answer_type"],
        "query_type": state["classification"]["query_type"],
        "confidence": response["confidence"],
        "citations": response["citations"],
        "limitations": response["limitations"],
        "recommended_action": response["recommended_action"],
        "evidence_package": build_evidence_block(response["citations"]) if response["citations"] else "",
        "trace": state["trace"] if include_trace else [],
        # Only text from sources the role may read is ever put into the context.
        "retrieved_context": state.get("context") if include_context else None,
        "retrieved_chunk_ids": retrieved_ids,
    }
