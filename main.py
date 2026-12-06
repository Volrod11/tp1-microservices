import base64
import binascii
import json
from typing import Annotated

from fastapi import FastAPI, Response, HTTPException, Depends, Query
import uuid
import datetime
from http import HTTPStatus
from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from models import Problem
from fastapi.exceptions import RequestValidationError

#Auth
from fastapi.security import OAuth2PasswordBearer
from typing import Annotated
import jwt

#Direct via SSE
import asyncio


from auth_config import JWT_AUDIENCE, JWT_ISSUER, JWT_SECRET
from storage import tasks
from models import Task, TaskStatus, TaskPage
from events import stream_events, publish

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

UNAUTHORIZED_RESPONSE = {
    "description": "Jeton absent, invalide ou expiré",
    "headers": {"WWW-Authenticate": {"schema": {"type": "string"}, "example": "Bearer"}},
    "content": {"application/problem+json": {"schema": Problem.model_json_schema()}},
}
FORBIDDEN_RESPONSE = {
    "description": "La tâche appartient à un autre utilisateur",
    "content": {"application/problem+json": {"schema": Problem.model_json_schema()}},
}

app = FastAPI(responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_ERROR_RESPONSE})

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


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


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)]) -> str:
    try:
        claims = jwt.decode(
            token,                                              #token en paramètre de la requete API dans AUthorization
            JWT_SECRET,                                         #jeton de verification
            algorithms=["HS256"],                               #algo utilisé
            issuer=JWT_ISSUER,                                  #verifie que iss correspond à l'emetteur attendu
            audience=JWT_AUDIENCE,                              #verifie que aud designe bien l'api
            options={"require": ["sub", "iss", "aud", "exp"]},  #champs obligatoires
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Jeton invalide ou expiré",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    return claims["sub"]


def get_owned_task(task_id: str, user_id: str) -> Task:
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tache introuvable")
    if task.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Cette tâche appartient à un autre utilisateur.")
    return task






"""-------------------------------------------------------------------------------------------------------------------------------------
-----------------------------------------------------------API de Gestion de Tâches-----------------------------------------------------
-------------------------------------------------------------------------------------------------------------------------------------"""
@app.get(
    "/tasks/events",
    summary="Écouter les événements de ses tâches",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Flux SSE des tâches du compte authentifié.",
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "example": 'data: {"type":"task.created","data":{"id":"9867cc8d-029f-47ec-bf08-463ba4cf2cf1"}}\n\n',
                }
            },
        },
    },
)
async def task_events(user_id: Annotated[str, Depends(get_current_user)]):
    return StreamingResponse(
        stream_events(user_id),
        media_type="text/event-stream"
    )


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
    user_id: Annotated[str, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    after: str | None = None,
):
    ordered_tasks = sorted(
        (task for task in tasks.values() if task.owner_id == user_id),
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
            403: FORBIDDEN_RESPONSE,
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
def read_task(
    user_id: Annotated[str, Depends(get_current_user)],
    task_id: str
):
    return get_owned_task(task_id, user_id)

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
async def create_task(
    user_id: Annotated[str, Depends(get_current_user)],
    description: Annotated[str, Query(min_length=1)]
):
    task_id = str(uuid.uuid4())
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    task = Task(id=task_id, description=description, created_at=created_at, owner_id=user_id)
    tasks[task_id] = task

    await publish(
        user_id,
        "task.created",
        {"id": task_id}
    )

    return Response(status_code=201, headers={"Location": f"/tasks/{task_id}"})


@app.put(
        "/tasks/{task_id}",
        response_model=Task,
        responses={
                    403: FORBIDDEN_RESPONSE,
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
async def update_taks(
    user_id: Annotated[str, Depends(get_current_user)],
    task_id: str,
    status: TaskStatus,
    description: Annotated[str, Query(min_length=1)]
):
    task = get_owned_task(task_id, user_id)
    task.status = status
    task.description = description

    await publish(
        user_id,
        "task.updated",
        {"id": task_id}
    )

    return task


@app.put(
        "/tasks/{task_id}/status",
        response_model=Task,
        responses={
                    403: FORBIDDEN_RESPONSE,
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
async def update_task_status(
    user_id: Annotated[str, Depends(get_current_user)],
    task_id: str,
    status: TaskStatus
):
    task = get_owned_task(task_id, user_id)
    task.status = status

    await publish(
        user_id,
        "task.updated",
        {"id": task_id}
    )

    return task



@app.patch(
        "/tasks/{task_id}",
        response_model=Task,
        responses={
                    403: FORBIDDEN_RESPONSE,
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
async def patch_task(
    user_id: Annotated[str, Depends(get_current_user)],
    task_id: str,
    status: TaskStatus | None = None,
    description: Annotated[str | None, Query(min_length=1)] = None,
):
    task = get_owned_task(task_id, user_id)

    if status is not None:
        task.status = status

    if description is not None:
        task.description = description    

    await publish(
        user_id,
        "task.updated",
        {"id": task_id}
    )
    
    return task


@app.delete(
        "/tasks/{task_id}",
        status_code=204,
        responses={
                    403: FORBIDDEN_RESPONSE,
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
async def delete_item(
    user_id: Annotated[str, Depends(get_current_user)],
    task_id: str
):
    get_owned_task(task_id, user_id)
    del tasks[task_id]

    await publish(
        user_id,
        "task.deleted",
        {"id": task_id}
    )

    return Response(status_code=204)
