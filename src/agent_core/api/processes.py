from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.state.models import Process
from agent_core.state.repository import ProcessRepository

router = APIRouter(prefix="/processes", tags=["processes"])
process_repo = ProcessRepository()


class CreateProcessRequest(BaseModel):
    id: str
    type: str = "general"
    title: str
    created_by: str


@router.post("", response_model=Process)
async def create_process(req: CreateProcessRequest):
    process = Process(
        id=req.id,
        type=req.type,
        title=req.title,
        created_by=req.created_by,
    )
    return await process_repo.create(process)


@router.get("/{process_id}", response_model=Process)
async def get_process(process_id: str):
    process = await process_repo.get(process_id)
    if not process:
        raise HTTPException(status_code=404, detail="Process not found")
    return process
