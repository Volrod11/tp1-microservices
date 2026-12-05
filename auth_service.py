import os
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import httpx
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import FastAPI, HTTPException, Request, Response
from joserfc.errors import JoseError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from generate_token import create_access_token


USER_DB_PATH = Path(__file__).with_name("auth_users.sqlite3")
NO_STORE = {"Cache-Control": "no-store"}


def get_or_create_user(google_sub: str) -> str:
    with closing(sqlite3.connect(USER_DB_PATH)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS auth_users (
                google_sub TEXT PRIMARY KEY NOT NULL,
                user_id TEXT UNIQUE NOT NULL
            )
        """)
        db.execute(
            """
            INSERT INTO auth_users (google_sub, user_id) VALUES (?, ?)
            ON CONFLICT(google_sub) DO NOTHING
            """,
            (google_sub, str(uuid4())),
        )
        user = db.execute(
            "SELECT user_id FROM auth_users WHERE google_sub = ?", (google_sub,)
        ).fetchone()
        return user[0]


app = FastAPI(title="Service d’authentification")

app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SESSION_SECRET"],
)

oauth = OAuth()
oauth.register(
    name="google",
    client_id=os.environ["ID_CLIENT_OAUTH"],
    client_secret=os.environ["CODE_SECRET_CLIENT_OAUTH"],
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid", "code_challenge_method": "S256"},
)


@app.get("/login")
async def login(request: Request):
    return await oauth.google.authorize_redirect(
        request, "http://127.0.0.1:8001/callback"
    )


@app.get("/callback")
async def callback(request: Request, response: Response) -> dict[str, str]:
    try:
        google_token = await oauth.google.authorize_access_token(request)
    except (OAuthError, JoseError):
        raise HTTPException(
            status_code=400,
            detail="Connexion Google refusée ou invalide.",
            headers=NO_STORE,
        ) from None
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="Le service Google est indisponible.",
            headers=NO_STORE,
        ) from None

    userinfo = google_token.get("userinfo")
    google_sub = userinfo.get("sub") if userinfo is not None else None
    if not isinstance(google_sub, str) or not google_sub:
        raise HTTPException(
            status_code=400,
            detail="Le compte Google n'a pas pu être identifié.",
            headers=NO_STORE,
        )

    user_id = await run_in_threadpool(get_or_create_user, google_sub)
    response.headers.update(NO_STORE)
    return {"token": create_access_token(user_id)}
