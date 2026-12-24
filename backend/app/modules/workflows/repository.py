from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.workflows.models import Workflow, WorkflowExecution


class WorkflowRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, workflow_id: int, owner_id: int) -> Workflow | None:
        return self.db.scalar(select(Workflow).where(Workflow.id == workflow_id, Workflow.owner_id == owner_id))

    def list(self, owner_id: int, skip: int, limit: int, active_only: bool) -> list[Workflow]:
        query = select(Workflow).where(Workflow.owner_id == owner_id)
        if active_only:
            query = query.where(Workflow.is_active.is_(True))
        return list(self.db.scalars(query.order_by(Workflow.id.desc()).offset(skip).limit(limit)))

    def save(self, workflow: Workflow) -> Workflow:
        self.db.add(workflow)
        self.db.commit()
        self.db.refresh(workflow)
        return workflow

    def delete(self, workflow: Workflow) -> None:
        self.db.delete(workflow)
        self.db.commit()

    def get_execution(self, execution_id: int, owner_id: int) -> WorkflowExecution | None:
        return self.db.scalar(select(WorkflowExecution).join(Workflow).where(
            WorkflowExecution.id == execution_id, Workflow.owner_id == owner_id
        ))

    def list_executions(self, workflow_id: int, owner_id: int, skip: int, limit: int) -> list[WorkflowExecution]:
        return list(self.db.scalars(select(WorkflowExecution).join(Workflow).where(
            WorkflowExecution.workflow_id == workflow_id, Workflow.owner_id == owner_id
        ).order_by(WorkflowExecution.id.desc()).offset(skip).limit(limit)))
