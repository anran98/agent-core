from fastapi import APIRouter

from agent_core.tasks.models import Task
from agent_core.tasks.repository import TaskRepository

router = APIRouter(prefix="/processes/{process_id}/tasks", tags=["tasks"])
task_repo = TaskRepository()


@router.get("", response_model=list[Task])
async def list_tasks(process_id: str):
    return await task_repo.list_by_process(process_id)
