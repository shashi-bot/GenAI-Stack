from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime


class WorkflowBase(BaseModel):
    name: str
    description: Optional[str] = None

class WorkflowCreate(WorkflowBase):
    workflow_data: Optional[Dict[str, Any]] = {}

class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    workflow_data: Optional[Dict[str, Any]] = {}
    is_active: Optional[bool] = None

class WorkflowResponse(WorkflowBase):
    id: int
    workflow_data: Optional[Dict[str, Any]]={}
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    owner_id: int
    class Config:
        from_attributes = True

class WorkflowExecutionCreate(BaseModel):
    workflow_id: int
    user_query: str

class WorkflowExecutionResponse(BaseModel):
    id: int
    workflow_id: int
    user_query: str
    execution_result: Optional[Dict[str, Any]] = None
    execution_status: str
    execution_logs: Optional[Dict[str, Any]] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class ComponentConfig(BaseModel):
    component_type: str
    config: Dict[str, Any]

class NodeData(BaseModel):
    label: str
    component_type: str
    config: Dict[str, Any]

    @validator('config')
    def validate_config(cls, v, values):
        component_type = values.get('component_type')
        if component_type == 'llm':
            if not v.get('apiKey'):
                raise ValueError('LLM Engine requires apiKey in config')
            if not v.get('model'):
                raise ValueError('LLM Engine requires model in config')
            if v.get('webSearchEnabled') and not v.get('serpApi'):
                raise ValueError('LLM Engine with web search enabled requires serpApi in config')
        elif component_type == 'knowledgeBase':
            if not v.get('apiKey'):
                raise ValueError('Knowledge Base requires apiKey in config')
        elif component_type == 'webSearch':
            if not v.get('apiKey'):
                raise ValueError('Web Search requires apiKey in config')
        return v

class WorkflowNode(BaseModel):
    id: str
    type: str
    position: Dict[str, float]
    data: NodeData

class WorkflowEdge(BaseModel):
    id: str
    source: str
    target: str
    sourceHandle: Optional[str] = None
    targetHandle: Optional[str] = None

class WorkflowData(BaseModel):
    nodes: List[WorkflowNode]
    edges: List[WorkflowEdge]
