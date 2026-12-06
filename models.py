from enum import Enum

from pydantic import BaseModel


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Task(BaseModel):
    id: str                 #UUID
    owner_id: str
    description: str
    status: TaskStatus = TaskStatus.TODO
    created_at: str         #time ISO 8601 

class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str

class TaskPage(BaseModel):
    items: list[Task]
    next: str | None = None
