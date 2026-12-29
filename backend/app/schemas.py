# -*- coding: utf-8 -*-
"""Pydantic 请求/响应模型。"""
from typing import Any

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(default="", max_length=32)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str
    is_admin: bool


class TokenOut(BaseModel):
    token: str
    user: UserOut


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class RestoreIn(BaseModel):
    version: int = Field(ge=1)


class ProjectCreateIn(BaseModel):
    name: str = Field(default="", max_length=120)
    category: str = Field(default="plastic_enclosure", max_length=40)
    description: str = Field(default="", max_length=4000)


class ProjectPatchIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: str = Field(default="auto", max_length=16)   # auto | model | concept
    context: str = Field(default="", max_length=2000)  # 界面上下文（当前标签页/参数/选中特征等）
    selected: list[dict[str, Any]] = Field(default_factory=list)  # 3D 视图当前选中的元素


class TemplateCreateIn(BaseModel):
    template_id: str = Field(max_length=64)
    name: str = Field(default="", max_length=120)
    params: dict[str, Any] = Field(default_factory=dict)


class TemplateParamsIn(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


class CodeRunIn(BaseModel):
    code: str = Field(min_length=1, max_length=100000)
    note: str = Field(default="", max_length=300)
    params: dict[str, Any] | None = None


# ─────────────────────────── v1.1 新增 ───────────────────────────

class ParamsApplyIn(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)
    note: str = Field(default="", max_length=300)


class BatchCreateIn(BaseModel):
    template_id: str = Field(default="", max_length=64)
    project_id: str = Field(default="", max_length=32)
    items: list[dict[str, Any]] = Field(default_factory=list)


class UserTemplateSaveIn(BaseModel):
    name: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=600)


class UserTemplateCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=600)
    code: str = Field(default="", max_length=100000)
    project_id: str = Field(default="", max_length=32)


class ShareCreateIn(BaseModel):
    version: int | None = Field(default=None, ge=1)
    expires_days: int = Field(default=0, ge=0, le=3650)
    title: str = Field(default="", max_length=160)


class TokenCreateIn(BaseModel):
    name: str = Field(default="", max_length=80)


class ImportIn(BaseModel):
    filename: str = Field(default="", max_length=200)
    data_b64: str = Field(default="", max_length=40_000_000)
    data: dict[str, Any] | None = None


class OwlpackImportIn(BaseModel):
    format: str = Field(default="", max_length=32)
    format_version: int = Field(default=1, ge=1, le=99)
    templates: list[dict[str, Any]] = Field(default_factory=list)
    data_b64: str = Field(default="", max_length=40_000_000)
    overwrite: bool = False


class ModelImportIn(BaseModel):
    filename: str = Field(default="", max_length=200)
    data_b64: str = Field(default="", max_length=60_000_000)
    name: str = Field(default="", max_length=120)
    category: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=4000)


class WebhookCreateIn(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    events: str = Field(default="*", max_length=300)
    secret: str = Field(default="", max_length=120)
    enabled: bool = True


class AnalysisReviewIn(BaseModel):
    version: int | None = Field(default=None, ge=1)
    material: str | None = Field(default=None, max_length=32)
    process: str | None = Field(default=None, max_length=32)
    infill: int = Field(default=25, ge=5, le=100)
    batch: int = Field(default=1000, ge=1, le=1000000)
