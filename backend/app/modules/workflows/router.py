"""Authenticated workflow endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.workflows.schemas import WorkflowCreate, WorkflowResponse, WorkflowUpdate, WorkflowExecutionResponse
from app.modules.workflows.service import WorkflowService

router = APIRouter()


@router.post("/", response_model=WorkflowResponse, status_code=201)
def create_workflow(payload: WorkflowCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return WorkflowService(db).create_workflow(payload, user.id)


@router.get("/", response_model=list[WorkflowResponse])
def list_workflows(skip: int = 0, limit: int = 100, active_only: bool = True,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return WorkflowService(db).get_workflows(user.id, max(skip, 0), limit, active_only)


@router.get("/executions/{execution_id}", response_model=WorkflowExecutionResponse)
def get_execution(execution_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    execution = WorkflowService(db).get_execution(execution_id, user.id)
    if not execution:
        raise HTTPException(404, "Execution not found")
    return execution


@router.get("/{workflow_id}", response_model=WorkflowResponse)
def get_workflow(workflow_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    workflow = WorkflowService(db).get_workflow(workflow_id, user.id)
    if not workflow:
        raise HTTPException(404, "Workflow not found")
    return workflow


@router.put("/{workflow_id}", response_model=WorkflowResponse)
def update_workflow(workflow_id: int, payload: WorkflowUpdate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    service = WorkflowService(db)
    if payload.workflow_data is not None:
        try:
            service.validate_workflow(payload.workflow_data)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    workflow = service.update_workflow(workflow_id, payload, user.id)
    if not workflow:
        raise HTTPException(404, "Workflow not found")
    return workflow


@router.delete("/{workflow_id}")
def delete_workflow(workflow_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not WorkflowService(db).delete_workflow(workflow_id, user.id):
        raise HTTPException(404, "Workflow not found")
    return {"message": "Workflow deleted"}


@router.post("/{workflow_id}/validate")
def validate_workflow(workflow_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = WorkflowService(db)
    workflow = service.get_workflow(workflow_id, user.id)
    if not workflow:
        raise HTTPException(404, "Workflow not found")
    try:
        return {"valid": True, "validation_details": service.validate_workflow(workflow.workflow_data)}
    except ValueError as exc:
        return {"valid": False, "message": str(exc), "validation_details": None}


@router.post("/{workflow_id}/execute", response_model=WorkflowExecutionResponse)
async def execute_workflow(workflow_id: int, user_query: str, db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    try:
        return await WorkflowService(db).execute_workflow(workflow_id, user_query, user.id)
    except ValueError as exc:
        raise HTTPException(404 if str(exc) == "Workflow not found" else 400, str(exc)) from exc


@router.get("/{workflow_id}/executions", response_model=list[WorkflowExecutionResponse])
def list_executions(workflow_id: int, skip: int = 0, limit: int = 50,
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = WorkflowService(db)
    if not service.get_workflow(workflow_id, user.id):
        raise HTTPException(404, "Workflow not found")
    return service.get_workflow_executions(workflow_id, user.id, max(skip, 0), limit)
