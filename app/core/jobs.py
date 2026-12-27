"""Việc chạy nền có tiến trình: tải model, dịch sẵn bộ đề."""
from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field
from typing import Awaitable, Callable


@dataclass
class Job:
    id: str
    status: str = "RUNNING"
    done: int = 0
    total: int = 0
    message: str = ""
    result: dict = field(default_factory=dict)
    stop: threading.Event = field(default_factory=threading.Event)

    def progress(self, done: int, total: int) -> None:
        self.done, self.total = done, total

    def public(self) -> dict:
        return {"id": self.id, "status": self.status, "done": self.done, "total": self.total,
                "message": self.message, "result": self.result}


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._tasks: set[asyncio.Task] = set()

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def start(self, job_id: str, work: Callable[[Job], Awaitable[None]]) -> Job:
        current = self.jobs.get(job_id)
        if current and current.status == "RUNNING":
            return current
        job = self.jobs[job_id] = Job(job_id)

        async def runner() -> None:
            try:
                await work(job)
                job.status = "STOPPED" if job.stop.is_set() else "DONE"
            except asyncio.CancelledError:
                job.status = "STOPPED"
                raise
            except Exception as error:  # ranh giới của việc nền: lỗi phải tới được giao diện
                job.status = "STOPPED" if job.stop.is_set() else "FAILED"
                job.message = str(error) or type(error).__name__

        task = asyncio.create_task(runner())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def shutdown(self) -> None:
        for job in self.jobs.values():
            job.stop.set()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
