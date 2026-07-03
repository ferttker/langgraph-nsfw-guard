from typing import Literal, Optional
from pydantic import BaseModel, Field


class NSFWResult(BaseModel):
    """Structured NSFW detection result produced by the vision LLM."""

    is_nsfw: bool = Field(description="是否判定为违规内容，true 表示违规，false 表示正常")
    nsfw_score: float = Field(ge=0, le=1, description="违禁内容置信度，0-1之间，越高表示越可能违规")
    normal_score: float = Field(ge=0, le=1, description="正常置信度,与 nsfw_score 互补")
    label: Literal["nsfw", "normal"] = Field(description="内容标签")
    risk_level: Literal["low", "medium", "high"] = Field(description="风险等级")
    suggestion: Literal["pass", "review", "block"] = Field(
        description="处理建议:pass 放行, review 人工复核, block 拦截"
    )
    confidence: float = Field(ge=0, le=1, description="模型判定的整体置信度")
    reason: str = Field(description="判定依据的简短说明,不超过 60 字")


class NSFWResponse(NSFWResult):
    inference_time_ms: int = Field(description="模型推理耗时,毫秒")
    status: Optional[str] = Field(default=None, description="入库后的审核状态")
    saved_id: Optional[int] = Field(default=None, description="数据库记录 ID")


class ErrorResponse(BaseModel):
    error: str
    message: str
    detail: Optional[str] = None
