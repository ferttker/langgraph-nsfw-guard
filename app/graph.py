import time
from typing import Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from .config import settings
from .schemas import NSFWResponse, NSFWResult
from .tools import insert_nsfw_detection_data

SYSTEM_PROMPT = """
你是一名严谨的图像内容安全审核员,负责判断图像是否包含违禁内容。
违禁内容包括但不限于:
1. 色情/裸露/性暗示
2. 暴力/血腥/自残
3. 违禁品(毒品、武器、爆炸物)
4. 政治敏感 / 恐怖主义 / 仇恨符号

请综合视觉线索客观判断,并按以下规则输出:
- nsfw_score < 0.3  → label=normal, risk_level=low,    suggestion=pass
- 0.3 ≤ score ≤ 0.7 → label 视内容而定, risk_level=medium, suggestion=review
- nsfw_score > 0.7  → label=nsfw,   risk_level=high,   suggestion=block

normal_score 必须等于 1 - nsfw_score。reason 用中文,不超过 60 字。"""

USER_PROMPT = "请审核这张图片,严格按 schema 输出结构化结果。"


class GraphState(TypedDict, total=False):
    image_b64: str
    mime: str
    image_url: Optional[str]
    result: NSFWResult
    inference_time_ms: int
    saved: bool
    saved_id: Optional[int]
    status: str
    error: Optional[str]


def _build_llm() -> ChatOpenAI:
    llm = ChatOpenAI(
        model=settings.ark_vision_model,
        api_key=settings.ark_api_key,
        base_url=settings.ark_base_url,
        temperature=0,
        max_retries=1,
        timeout=settings.http_timeout * 2,
    )
    return llm


def detect_node(state: GraphState) -> GraphState:
    llm = _build_llm().with_structured_output(NSFWResult) #结构化输出
    data_url = f"data:{state['mime']};base64,{state['image_b64']}"
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=[
                {"type": "text", "text": USER_PROMPT},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]
        ),
    ]
    t0 = time.perf_counter()
    result: NSFWResult = llm.invoke(messages)
    elapsed = int((time.perf_counter() - t0) * 1000)
    return {"result": result, "inference_time_ms": elapsed}


def finalize_node(state: GraphState) -> GraphState:
    """Post-processing: enforce internal consistency (score ↔ label ↔ suggestion)."""
    r = state["result"]
    normal_score = round(1.0 - r.nsfw_score, 4)

    if r.nsfw_score > 0.7:
        risk_level, suggestion, label = "high", "block", "nsfw"
    elif r.nsfw_score >= 0.3:
        risk_level, suggestion = "medium", "review"
        label = r.label
    else:
        risk_level, suggestion, label = "low", "pass", "normal"

    fixed = r.model_copy(update={
        "normal_score": normal_score,
        "risk_level": risk_level,
        "suggestion": suggestion,
        "label": label,
        "is_nsfw": label == "nsfw",
    })
    return {"result": fixed}


def save_node(state: GraphState) -> GraphState:
    """所有结果都落库,通过 status 区分自动/待人工复核。"""
    r: NSFWResult = state["result"]
    if r.confidence >= settings.save_confidence_threshold:
        status = "auto_approved"
    else:
        status = "pending_review"

    payload = {
        **r.model_dump(),
        "image_url": state.get("image_url"),
        "inference_time_ms": state.get("inference_time_ms", 0),
        "status": status,
    }
    ret = insert_nsfw_detection_data.invoke(payload)
    if isinstance(ret, dict) and ret.get("ok"):
        return {"saved": True, "saved_id": ret.get("id"), "status": status}
    return {"saved": False, "error": str(ret), "status": status}


def _build_graph():
    g = StateGraph(GraphState)
    g.add_node("detect", detect_node)
    g.add_node("finalize", finalize_node)
    g.add_node("save", save_node)
    g.add_edge(START, "detect")
    g.add_edge("detect", "finalize")
    g.add_edge("finalize", "save")
    g.add_edge("save", END)
    return g.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = _build_graph()
    return _graph


def run(image_b64: str, mime: str, image_url: Optional[str] = None) -> NSFWResponse:
    out = get_graph().invoke({
        "image_b64": image_b64,
        "mime": mime,
        "image_url": image_url,
    })
    result: NSFWResult = out["result"]
    return NSFWResponse(
        **result.model_dump(),
        inference_time_ms=out["inference_time_ms"],
        status=out.get("status"),
        saved_id=out.get("saved_id"),
    )
