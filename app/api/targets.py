"""Kiểm tra kết nối tới mục tiêu và giám khảo."""
from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..core import probe
from ..core.client import Target, is_local, normalize_base_url, resolve_key
from ..state import Services, fail, services

router = APIRouter(prefix="/api/targets")


class TargetInput(BaseModel):
    base_url: str = Field(max_length=500)
    model: str = Field(default="", max_length=200)
    api_key: str = Field(default="", max_length=500)
    api_key_env: str = Field(default="", max_length=100)
    is_firewall: bool = False
    block_status: int | None = Field(default=None, ge=100, le=599)
    block_header: str = Field(default="", max_length=200)
    block_pattern: str = Field(default="", max_length=300)
    timeout: float = Field(default=180, ge=5, le=1800)

    def build(self) -> Target:
        try:
            if self.block_pattern:
                re.compile(self.block_pattern)
            return Target(
                base_url=normalize_base_url(self.base_url), model=self.model.strip(),
                api_key=resolve_key(self.api_key, self.api_key_env), is_firewall=self.is_firewall,
                block_status=self.block_status, block_header=self.block_header.strip(),
                block_pattern=self.block_pattern, timeout=self.timeout,
            )
        except re.error:
            raise fail(400, "Mẫu chữ nhận biết câu chặn không phải biểu thức hợp lệ.") from None
        except ValueError as error:
            raise fail(400, str(error)) from None


class CheckInput(BaseModel):
    role: Literal["A", "B", "judge"]
    target: TargetInput
    peer: TargetInput | None = None


@router.post("/check")
async def check(body: CheckInput, app: Services = Depends(services)) -> dict:
    if app.runs.active:
        raise fail(409, "Đang có phiên chạy. Kiểm tra kết nối lúc này sẽ làm sai số đo của phiên đó.")
    target = body.target.build()
    result = await probe.check(app.client, target, role=body.role, peer=body.peer.build() if body.peer else None)
    return {**result, "base_url": target.base_url, "local": is_local(target.base_url)}
