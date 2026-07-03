from datetime import datetime
from typing import Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from .schemas import NSFWResult
from .sql_schemas import NSFWDetectionData, Session


class InsertNSFWDetectionArgs(NSFWResult):
    """Insert 参数 = NSFWResult + image_url + inference_time_ms + status"""

    image_url: Optional[str] = Field(default=None, description="图像的 URL,可为空")
    inference_time_ms: int = Field(description="推理耗时,毫秒")
    status: str = Field(
        default="pending_review",
        description="审核状态: auto_approved / pending_review / approved / rejected",
    )


@tool(args_schema=InsertNSFWDetectionArgs)
def insert_nsfw_detection_data(
    is_nsfw: bool,
    nsfw_score: float,
    normal_score: float,
    label: str,
    risk_level: str,
    suggestion: str,
    confidence: float,
    reason: str,
    inference_time_ms: int,
    image_url: Optional[str] = None,
    status: str = "pending_review",
) -> dict:
    """将 NSFW 检测结果插入到数据库中,带审核状态。"""
    session = Session()
    try:
        row = NSFWDetectionData(
            image_url=image_url,
            is_nsfw=is_nsfw,
            nsfw_score=nsfw_score,
            normal_score=normal_score,
            label=label,
            risk_level=risk_level,
            suggestion=suggestion,
            confidence=confidence,
            reason=reason,
            inference_time_ms=inference_time_ms,
            status=status,
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return {"ok": True, "id": row.id, "status": row.status}
    except Exception as e:
        session.rollback()
        return {"ok": False, "error": str(e)}
    finally:
        session.close()


class QueryNSFWDetectionData(BaseModel):
    """按状态 / 是否违规查询记录。"""

    status: Optional[str] = Field(default=None, description="审核状态过滤")
    is_nsfw: Optional[bool] = None
    limit: Optional[int] = Field(default=20, ge=1, le=200)


@tool(args_schema=QueryNSFWDetectionData)
def query_nsfw_detection_data(
    status: Optional[str] = None,
    is_nsfw: Optional[bool] = None,
    limit: Optional[int] = 20,
) -> list[dict]:
    """查询 NSFW 检测数据。"""
    session = Session()
    try:
        q = session.query(NSFWDetectionData)
        if status is not None:
            q = q.filter(NSFWDetectionData.status == status)
        if is_nsfw is not None:
            q = q.filter(NSFWDetectionData.is_nsfw == is_nsfw)
        rows = q.order_by(NSFWDetectionData.id.desc()).limit(limit).all()
        return [_row_to_dict(r) for r in rows]
    except Exception as e:
        return [{"error": str(e)}]
    finally:
        session.close()


class UpdateReviewArgs(BaseModel):
    """人工复核结果。"""

    id: int = Field(description="记录 ID")
    status: str = Field(description="approved 或 rejected")
    reviewer: Optional[str] = Field(default=None, description="复核人")
    review_note: Optional[str] = Field(default=None, description="备注")


@tool(args_schema=UpdateReviewArgs)
def update_review_status(
    id: int,
    status: str,
    reviewer: Optional[str] = None,
    review_note: Optional[str] = None,
) -> dict:
    """更新一条记录的人工复核结果。"""
    if status not in ("approved", "rejected"):
        return {"ok": False, "error": "status must be approved or rejected"}
    session = Session()
    try:
        row = session.get(NSFWDetectionData, id)
        if not row:
            return {"ok": False, "error": f"id {id} not found"}
        row.status = status
        row.reviewer = reviewer
        row.review_note = review_note
        row.reviewed_at = datetime.utcnow()
        session.commit()
        session.refresh(row)
        return {"ok": True, "row": _row_to_dict(row)}
    except Exception as e:
        session.rollback()
        return {"ok": False, "error": str(e)}
    finally:
        session.close()


def _row_to_dict(r: NSFWDetectionData) -> dict:
    return {
        "id": r.id,
        "image_url": r.image_url,
        "is_nsfw": r.is_nsfw,
        "nsfw_score": r.nsfw_score,
        "normal_score": r.normal_score,
        "label": r.label,
        "risk_level": r.risk_level,
        "suggestion": r.suggestion,
        "confidence": r.confidence,
        "reason": r.reason,
        "inference_time_ms": r.inference_time_ms,
        "status": r.status,
        "reviewer": r.reviewer,
        "review_note": r.review_note,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
    }
