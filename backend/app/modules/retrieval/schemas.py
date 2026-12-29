from pydantic import BaseModel, Field


class SearchQuery(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    document_ids: list[int] = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class SearchResult(BaseModel):
    chunk_id: int
    document_id: int
    document_name: str
    page_number: int | None
    chunk_text: str
    similarity_score: float
