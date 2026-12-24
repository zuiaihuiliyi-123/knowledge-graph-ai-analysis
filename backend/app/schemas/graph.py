"""图谱编辑请求模型（节点 / 关系）。"""

from typing import Literal

from pydantic import BaseModel, Field


class FusionReview(BaseModel):
    document_id: int = Field(gt=0)
    other_id: int = Field(gt=0)
    left_id: str = Field(min_length=1, max_length=191)
    right_id: str = Field(min_length=1, max_length=191)
    revision: int = Field(ge=0)
    decision: Literal["ACCEPT", "REJECT", "RESET"]


class NodeCreate(BaseModel):
    name: str
    category: str = "概念"
    description: str = ""


class NodeUpdate(BaseModel):
    # str | None：Pydantic v2 下 `str = None` 不接受显式 null（语义均为「不修改该字段」）
    name: str | None = None
    category: str | None = None
    description: str | None = None


class EdgeCreate(BaseModel):
    source: str  # 源知识点 kp_id
    target: str  # 目标知识点 kp_id
    type: str = "RELATED_TO"
