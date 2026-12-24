"""Validated workflow storage and deterministic execution."""

from collections import deque
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.integrations.gemini import GeminiProvider
from app.integrations.web_search import WebSearchService
from app.modules.retrieval.service import EmbeddingService
from app.modules.workflows.models import Workflow, WorkflowExecution
from app.modules.workflows.repository import WorkflowRepository
from app.modules.workflows.schemas import WorkflowCreate, WorkflowUpdate


SECRET_FIELDS = {"apikey", "serpapi", "token", "secret", "password", "authorization"}
NODE_TYPES = {"userQuery", "knowledgeBase", "llm", "webSearch", "outputN"}


def remove_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: remove_secrets(item) for key, item in value.items()
                if key.lower() not in SECRET_FIELDS}
    if isinstance(value, list):
        return [remove_secrets(item) for item in value]
    return value


class WorkflowService:
    def __init__(self, db: Session, llm: GeminiProvider | None = None,
                 retrieval: EmbeddingService | None = None,
                 web_search: WebSearchService | None = None):
        self.db = db
        self.repository = WorkflowRepository(db)
        self.llm = llm or GeminiProvider()
        self.retrieval = retrieval or EmbeddingService(db)
        self.web_search = web_search or WebSearchService()

    def create_workflow(self, data: WorkflowCreate, owner_id: int) -> Workflow:
        graph = remove_secrets(data.workflow_data or {"nodes": [], "edges": []})
        return self.repository.save(Workflow(
            name=data.name, description=data.description,
            workflow_data=graph, owner_id=owner_id, is_active=True,
        ))

    def get_workflow(self, workflow_id: int, owner_id: int) -> Workflow | None:
        return self.repository.get(workflow_id, owner_id)

    def get_workflows(self, owner_id: int, skip: int = 0, limit: int = 100,
                      active_only: bool = True) -> list[Workflow]:
        return self.repository.list(owner_id, skip, min(limit, 100), active_only)

    def update_workflow(self, workflow_id: int, data: WorkflowUpdate, owner_id: int) -> Workflow | None:
        workflow = self.repository.get(workflow_id, owner_id)
        if not workflow:
            return None
        updates = data.model_dump(exclude_unset=True)
        if "workflow_data" in updates:
            updates["workflow_data"] = remove_secrets(updates["workflow_data"])
        for key, value in updates.items():
            setattr(workflow, key, value)
        workflow.updated_at = datetime.now(timezone.utc)
        return self.repository.save(workflow)

    def delete_workflow(self, workflow_id: int, owner_id: int) -> bool:
        workflow = self.repository.get(workflow_id, owner_id)
        if not workflow:
            return False
        self.repository.delete(workflow)
        return True

    def validate_workflow(self, graph: dict) -> dict:
        nodes = graph.get("nodes") or []
        edges = graph.get("edges") or []
        if not nodes:
            raise ValueError("Workflow needs nodes")
        by_id = {node["id"]: node for node in nodes}
        if len(by_id) != len(nodes):
            raise ValueError("Node IDs must be unique")
        types = [node.get("data", {}).get("component_type") for node in nodes]
        if any(kind not in NODE_TYPES for kind in types):
            raise ValueError("Workflow contains an unsupported component")
        for required in ("userQuery", "llm", "outputN"):
            if required not in types:
                raise ValueError(f"Workflow needs a {required} component")
        if types.count("userQuery") != 1:
            raise ValueError("Workflow needs exactly one userQuery component")
        graph_edges = {node_id: set() for node_id in by_id}
        indegree = {node_id: 0 for node_id in by_id}
        for edge in edges:
            source, target = edge["source"], edge["target"]
            if source not in by_id or target not in by_id:
                raise ValueError("Workflow edge references a missing node")
            if target not in graph_edges[source]:
                graph_edges[source].add(target)
                indegree[target] += 1
        queue = deque(node_id for node_id in by_id if indegree[node_id] == 0)
        order = []
        while queue:
            node_id = queue.popleft()
            order.append(node_id)
            for target in graph_edges[node_id]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if len(order) != len(nodes):
            raise ValueError("Workflow contains a cycle")
        start_id = nodes[types.index("userQuery")]["id"]
        reachable, pending = set(), [start_id]
        while pending:
            node_id = pending.pop()
            if node_id not in reachable:
                reachable.add(node_id)
                pending.extend(graph_edges[node_id])
        if len(reachable) != len(nodes):
            raise ValueError("Every workflow node must connect to the user query")
        return {"nodes_count": len(nodes), "edges_count": len(edges), "components": types,
                "execution_order": order}

    async def execute_workflow(self, workflow_id: int, user_query: str, owner_id: int) -> WorkflowExecution:
        workflow = self.repository.get(workflow_id, owner_id)
        if not workflow:
            raise ValueError("Workflow not found")
        execution = WorkflowExecution(
            workflow_id=workflow_id, user_query=user_query, execution_status="running"
        )
        self.repository.save(execution)
        try:
            execution.execution_result = await self._run(workflow.workflow_data, user_query, owner_id)
            execution.execution_status = "completed"
        except Exception as exc:
            execution.execution_status = "failed"
            execution.execution_logs = {"error": str(exc)}
        execution.completed_at = datetime.now(timezone.utc)
        return self.repository.save(execution)

    async def _run(self, graph: dict, user_query: str, owner_id: int) -> dict:
        order = self.validate_workflow(graph)["execution_order"]
        nodes = {node["id"]: node for node in graph["nodes"]}
        context: dict[str, Any] = {"user_query": user_query, "sources": []}
        for node_id in order:
            node = nodes[node_id]
            kind = node["data"]["component_type"]
            config = node["data"].get("config") or {}
            if kind == "knowledgeBase":
                ids = [int(item["id"]) for item in config.get("selectedDocuments", [])]
                if ids:
                    results = await self.retrieval.search_similar(
                        user_query, owner_id, int(config.get("top_k", 5)), ids
                    )
                    context["knowledge_context"] = "\n\n".join(
                        f"Document: {item.document_name}\nContent: {item.chunk_text}" for item in results
                    )
                    context["sources"] = [item.model_dump() for item in results]
            elif kind == "webSearch":
                results = await self.web_search.search(
                    user_query, int(config.get("numResults", 5)), config.get("searchAPI", "Brave Search")
                )
                context["web_context"] = "\n".join(
                    f"{item['title']}: {item['snippet']}" for item in results
                )
            elif kind == "llm":
                prompt = user_query
                if context.get("knowledge_context"):
                    prompt = f"Evidence:\n{context['knowledge_context']}\n\nQuestion: {prompt}"
                if context.get("web_context"):
                    prompt += f"\n\nWeb results:\n{context['web_context']}"
                context["llm_response"] = await self.llm.generate_response(
                    config.get("prompt") or "Answer using the supplied evidence when available.",
                    prompt,
                    float(config.get("temperature", 0.7)),
                )
            elif kind == "outputN":
                context["response"] = context.get("llm_response") or ""
        return {"response": context.get("response") or context.get("llm_response") or "",
                "sources": context["sources"], "metadata": {"model_used": "gemini"}}

    def get_workflow_executions(self, workflow_id: int, owner_id: int,
                                skip: int = 0, limit: int = 50) -> list[WorkflowExecution]:
        return self.repository.list_executions(workflow_id, owner_id, skip, min(limit, 100))

    def get_execution(self, execution_id: int, owner_id: int) -> WorkflowExecution | None:
        return self.repository.get_execution(execution_id, owner_id)
