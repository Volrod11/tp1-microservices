import base64
import binascii
import json
from typing import Annotated

from fastapi import FastAPI, Response, HTTPException, Query
import uuid
import datetime
from http import HTTPStatus
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from models import Problem
from fastapi.exceptions import RequestValidationError

from storage import tasks
from models import Task, TaskStatus, TaskPage

# Documentation commune aux erreurs de validation de toutes les routes.
VALIDATION_ERROR_RESPONSE = {
    "description": "Paramètres invalides",
    "content": {
        "application/problem+json": {
            "schema": Problem.model_json_schema(),
            "example": {
                "type": "about:blank",
                "title": "Unprocessable Content",
                "status": 422,
                "detail": "Les paramètres envoyés ne sont pas valides.",
                "instance": "/tasks",
            },
        }
    },
}

app = FastAPI(responses={422: VALIDATION_ERROR_RESPONSE})


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException):
    problem = Problem(
        title=HTTPStatus(exc.status_code).phrase,
        status=exc.status_code,
        detail=str(exc.detail),
        instance=request.url.path,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=problem.model_dump(),
        media_type="application/problem+json",
        headers=exc.headers,
    )

@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    problem = Problem(
        title="Unprocessable Content",
        status=422,
        detail="Les paramètres envoyés ne sont pas valides.",
        instance=request.url.path,
    )

    return JSONResponse(
        status_code=422,
        content=problem.model_dump(),
        media_type="application/problem+json",
    )



def encode_cursor(task: Task) -> str:
    position = {
        "created_at": task.created_at,
        "id": task.id,
    }

    raw = json.dumps(position).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime.datetime, str]:
    try:
        raw = base64.b64decode(cursor, altchars=b"-_", validate=True)
        position = json.loads(raw)

        if not isinstance(position, dict):
            raise ValueError("Le curseur doit contenir une position")

        date = datetime.datetime.fromisoformat(position["created_at"])
        task_id = position["id"]

        if date.utcoffset() is None or not isinstance(task_id, str) or not task_id:
            raise ValueError("Position invalide")

        return date, task_id

    except (binascii.Error, UnicodeDecodeError, ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Curseur invalide") from None


@app.get(
    "/tasks",
    response_model=TaskPage,
    responses={
        400: {
            "description": "Curseur invalide",
            "content": {
                "application/problem+json": {
                    "example": {
                        "type": "about:blank",
                        "title": "Bad Request",
                        "status": 400,
                        "detail": "Curseur invalide",
                        "instance": "/tasks",
                    }
                }
            },
        }
    },
)
def read_root(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    after: str | None = None,
):
    ordered_tasks = sorted(
        tasks.values(),
        key=lambda task: (
            datetime.datetime.fromisoformat(task.created_at),
            task.id,
        ),
    )

    if after is not None:
        position = decode_cursor(after)
        ordered_tasks = [
            task
            for task in ordered_tasks
            if (
                datetime.datetime.fromisoformat(task.created_at),
                task.id,
            ) > position
        ]

    page = ordered_tasks[:limit]
    has_more = len(ordered_tasks) > limit
    next_cursor = encode_cursor(page[-1]) if has_more else None

    return TaskPage(items=page, next=next_cursor)


@app.get(
        "/tasks/{task_id}",
        response_model=Task,
        responses={
            404: {
                "description": "Tâche introuvable",
                "content": {
                    "application/problem+json": {
                        "example": {
                            "type": "about:blank",
                            "title": "Not Found",
                            "status": 404,
                            "detail": "Tache introuvable",
                            "instance": "/tasks/inexistant"
                        }
                    }
                }
            }
        })
def read_task(task_id: str):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Tache introuvable")
    return tasks[task_id]

@app.post(
    "/tasks",
    status_code=201,
    response_class=Response,
    responses={
        201: {
            "description": "Tâche créée, sans corps de réponse",
            "headers": {
                "Location": {
                    "description": "Chemin de la tâche créée",
                    "schema": {"type": "string"},
                    "example": "/tasks/9867cc8d-029f-47ec-bf08-463ba4cf2cf1",
                }
            },
        }
    },
)
def create_task(description: Annotated[str, Query(min_length=1)]):
    id = str(uuid.uuid4())
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    task = Task(id = id, description = description, created_at = created_at)
    tasks[id] = task
    return Response(status_code=201, headers={"Location": f"/tasks/{id}"})


@app.put(
        "/tasks/{task_id}",
        response_model=Task,
        responses={
                    404: {
                        "description": "Tâche introuvable",
                        "content": {
                            "application/problem+json": {
                                "example": {
                                    "type": "about:blank",
                                    "title": "Not Found",
                                    "status": 404,
                                    "detail": "Tache introuvable",
                                    "instance": "/tasks/inexistant"
                                }
                            }
                        }
                    }
                })
def update_taks(task_id: str, status: TaskStatus, description: Annotated[str, Query(min_length=1)]):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Tache introuvable")

    task = tasks[task_id]
    task.status = status
    task.description = description
    return task


@app.put(
        "/tasks/{task_id}/status",
        response_model=Task,
        responses={
                    404: {
                        "description": "Tâche introuvable",
                        "content": {
                            "application/problem+json": {
                                "example": {
                                    "type": "about:blank",
                                    "title": "Not Found",
                                    "status": 404,
                                    "detail": "Tache introuvable",
                                    "instance": "/tasks/inexistant"
                                }
                            }
                        }
                    }
                })
def update_task_status(task_id: str, status: TaskStatus):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Tache introuvable")
    task = tasks[task_id]
    task.status = status
    return task



@app.patch(
        "/tasks/{task_id}",
        response_model=Task,
        responses={
                    404: {
                        "description": "Tâche introuvable",
                        "content": {
                            "application/problem+json": {
                                "example": {
                                    "type": "about:blank",
                                    "title": "Not Found",
                                    "status": 404,
                                    "detail": "Tache introuvable",
                                    "instance": "/tasks/inexistant"
                                }
                            }
                        }
                    }
                })
def patch_task(
    task_id: str,
    status: TaskStatus | None = None,
    description: Annotated[str | None, Query(min_length=1)] = None,
):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Tache introuvable")

    task = tasks[task_id]

    if status is not None:
        task.status = status

    if description is not None:
        task.description = description    
    
    return task


@app.delete(
        "/tasks/{task_id}",
        status_code=204,
        responses={
                    404: {
                        "description": "Tâche introuvable",
                        "content": {
                            "application/problem+json": {
                                "example": {
                                    "type": "about:blank",
                                    "title": "Not Found",
                                    "status": 404,
                                    "detail": "Tache introuvable",
                                    "instance": "/tasks/inexistant"
                                }
                            }
                        }
                    }
                })
def delete_item(task_id: str):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Tache introuvable")
    task = tasks[task_id]
    del tasks[task_id]
    return Response(status_code=204)

