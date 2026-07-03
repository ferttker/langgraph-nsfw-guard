from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import settings
from .graph import run
from .schemas import ErrorResponse, NSFWResponse
from .sql_schemas import init_db
from .tools import query_nsfw_detection_data, update_review_status
from .utils import ImageError, fetch_url, validate_and_encode

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"

app = FastAPI(
    title="LLM NSFW Detection API",
    description="基于 LangGraph + 豆包视觉大模型的图像内容审核服务",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if WEB_DIR.is_dir():
    app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


@app.on_event("startup")
def _on_startup():
    init_db()


@app.get("/", include_in_schema=False)
def index():
    index_file = WEB_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return JSONResponse({"message": "web UI not found"}, status_code=404)


@app.get("/health")
def health():
    return {"status": "ok", "model": settings.ark_vision_model}


@app.post(
    "/image/nsfw",
    response_model=NSFWResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def image_nsfw(
    file: Optional[UploadFile] = File(default=None),
    url: Optional[str] = Form(default=None),
):
    if file is None and not url:
        raise HTTPException(
            status_code=400,
            detail={"error": "bad_request", "message": "must provide 'file' or 'url'"},
        )

    try:
        if file is not None:
            image_bytes = await file.read()
        else:
            image_bytes = await fetch_url(url)
        b64, mime = validate_and_encode(image_bytes)
    except ImageError as e:
        raise HTTPException(
            status_code=413 if "too large" in str(e) else 400,
            detail={"error": "invalid_image", "message": str(e)},
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail={"error": "fetch_failed", "message": str(e)},
        )

    try:
        result = run(b64, mime, image_url=url)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": "inference_failed", "message": str(e)},
        )

    return result


# ================= 人工复核相关 =================

class ReviewUpdate(BaseModel):
    status: str  # approved / rejected
    reviewer: Optional[str] = None
    review_note: Optional[str] = None


@app.get("/reviews")
def list_reviews(
    status: Optional[str] = Query(default=None, description="过滤审核状态"),
    is_nsfw: Optional[bool] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
):
    """查询检测记录,支持按 status 过滤。"""
    return query_nsfw_detection_data.invoke({
        "status": status,
        "is_nsfw": is_nsfw,
        "limit": limit,
    })


@app.patch("/reviews/{record_id}")
def review(record_id: int, body: ReviewUpdate):
    """人工复核:approved 或 rejected。"""
    ret = update_review_status.invoke({
        "id": record_id,
        "status": body.status,
        "reviewer": body.reviewer,
        "review_note": body.review_note,
    })
    if not ret.get("ok"):
        raise HTTPException(status_code=400, detail=ret)
    return ret["row"]
