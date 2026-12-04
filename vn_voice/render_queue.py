import asyncio
import uuid
from typing import Any, Callable, Coroutine, Dict


class RenderQueue:
    """Hàng đợi render nền (Background Render Queue) theo dõi tiến độ & trạng thái."""

    def __init__(self):
        self.jobs: Dict[str, Dict[str, Any]] = {}

    def create_job(self, name: str) -> str:
        job_id = uuid.uuid4().hex[:10]
        self.jobs[job_id] = {
            "id": job_id,
            "name": name,
            "status": "pending",
            "progress": 0,
            "result": None,
            "error": None,
        }
        return job_id

    async def run_job(self, job_id: str, coro_fn: Callable[[], Coroutine[Any, Any, Any]]):
        self.jobs[job_id]["status"] = "running"
        self.jobs[job_id]["progress"] = 25
        try:
            result = await coro_fn()
            self.jobs[job_id]["status"] = "completed"
            self.jobs[job_id]["progress"] = 100
            self.jobs[job_id]["result"] = result
        except Exception as e:
            self.jobs[job_id]["status"] = "failed"
            self.jobs[job_id]["error"] = str(e)

    def enqueue(self, name: str, coro_fn: Callable[[], Coroutine[Any, Any, Any]]) -> str:
        job_id = self.create_job(name)
        asyncio.create_task(self.run_job(job_id, coro_fn))
        return job_id

    def get_job(self, job_id: str) -> Dict[str, Any]:
        return self.jobs.get(job_id, {"error": "Job không tồn tại"})
