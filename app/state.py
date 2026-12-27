"""Các dịch vụ dùng chung của một tiến trình máy chủ."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException, Request

from .core.client import LLMClient
from .core.events import EventHub
from .core.jobs import JobManager
from .core.runner import RunManager
from .core.translator import TranslationService
from .db import Database


@dataclass
class Services:
    db: Database
    client: LLMClient
    translations: TranslationService
    hub: EventHub
    runs: RunManager
    jobs: JobManager

    @classmethod
    def build(cls, db: Database) -> "Services":
        client, hub = LLMClient(), EventHub()
        translations = TranslationService(db, client, db.get_settings()["translator_device"])
        return cls(db, client, translations, hub, RunManager(db, client, translations, hub), JobManager())

    async def close(self) -> None:
        await self.runs.shutdown()
        await self.jobs.shutdown()
        await self.client.aclose()
        self.db.close()


def services(request: Request) -> Services:
    return request.app.state.services


def fail(status: int, message: str, **extra) -> HTTPException:
    return HTTPException(status, detail={"message": message, **extra})
