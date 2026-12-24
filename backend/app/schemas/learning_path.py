"""学习路径请求模型。"""

from pydantic import BaseModel


class TargetPathRequest(BaseModel):
    target: str  # 目标知识点
    course_id: str | None = None
    document_id: str | None = None
    kp_id: str | None = None  # 可选：指定知识点主键，避免跨文档同名目标串档
