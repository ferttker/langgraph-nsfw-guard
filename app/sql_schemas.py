from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

Base = declarative_base()


class NSFWDetectionData(Base):
    __tablename__ = "nsfw_detection_data"

    id = Column(Integer, primary_key=True, index=True)
    image_url = Column(String(1024), index=True, nullable=True)
    is_nsfw = Column(Boolean)
    nsfw_score = Column(Float)
    normal_score = Column(Float)
    label = Column(String(32))
    risk_level = Column(String(16))
    suggestion = Column(String(16))
    confidence = Column(Float)
    reason = Column(String(512))
    inference_time_ms = Column(Integer)

    # 审核状态: auto_approved / pending_review / approved / rejected
    status = Column(String(32), index=True, default="pending_review")
    reviewer = Column(String(64), nullable=True)
    review_note = Column(String(512), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)


engine = create_engine(
    settings.db_url
)

Session = sessionmaker(bind=engine)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
