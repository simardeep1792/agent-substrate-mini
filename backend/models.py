from pydantic import BaseModel, Field


class CreateSessionsRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=10000)


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class LoadSessionRequest(BaseModel):
    session_id: str
    state: dict


class WorkerMessageRequest(BaseModel):
    session_id: str
    message: str


class HibernateRequest(BaseModel):
    session_id: str

