import os
import time
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import security
from .analyze import analyze
from .answer import answer
from .db import Event, Project, SessionToken, User, make_sessionmaker
from .ingest import MAX_ARCHIVE_BYTES, IngestError, read_archive
from .search import SearchIndex

MAX_PROJECTS = 20
MAX_CHUNKS = 5000  # bounds the memory and CPU needed to build one search index
COOKIE = "patchbay_session"


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)


def create_app(database_url: str | None = None, static_dir: str | None = None) -> FastAPI:
    app = FastAPI(title="Patchbay API", version="0.1.0")
    sessions = make_sessionmaker(database_url)
    auth_limit = security.RateLimiter(int(os.getenv("AUTH_RATE_LIMIT", "10")))
    api_limit = security.RateLimiter(120)
    dummy_hash = security.hash_password("not-a-real-account")
    secure_cookie = os.getenv("COOKIE_SECURE", "false").lower() == "true"

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/"):
            client = request.client.host if request.client else "unknown"
            if not api_limit.allow(client) or (path.startswith("/api/auth/") and request.method == "POST"
                                               and not auth_limit.allow(client)):
                return JSONResponse({"detail": "Too many requests"}, status_code=429)
            # CSRF defence in depth: browsers cannot set this header cross-origin without a CORS grant.
            if request.method not in ("GET", "HEAD", "OPTIONS") and "x-patchbay" not in request.headers:
                return JSONResponse({"detail": "Missing X-Patchbay header"}, status_code=403)
            if "transfer-encoding" in request.headers:  # would bypass the size check below
                return JSONResponse({"detail": "Content-Length required"}, status_code=411)
            length = request.headers.get("content-length", "0")
            if not length.isdigit() or int(length) > MAX_ARCHIVE_BYTES + 100_000:
                return JSONResponse({"detail": "Request too large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "frame-ancestors 'none'")
        return response

    def db():
        with sessions() as session:
            yield session

    def current_user(request: Request, session: Session = Depends(db)) -> User:
        token = request.cookies.get(COOKIE, "")
        record = session.get(SessionToken, security.token_hash(token)) if token else None
        if record is None or record.expires_at < time.time():
            raise HTTPException(401, "Sign in required")
        return session.get(User, record.user_id)

    def owned(project_id: int, user: User = Depends(current_user), session: Session = Depends(db)) -> Project:
        project = session.get(Project, project_id)
        if project is None or project.user_id != user.id:
            raise HTTPException(404, "Project not found")  # never reveal other users' ids
        return project

    @lru_cache(maxsize=4)
    def index_for(project_id: int, stamp: str) -> SearchIndex:
        with sessions() as session:
            return SearchIndex(session.get(Project, project_id).analysis["chunks"])

    def log(session: Session, user_id: int, action: str, detail: str = "", latency=None, tokens=None):
        session.add(Event(user_id=user_id, action=action, detail=detail[:200], latency_ms=latency,
                          tokens=tokens))
        session.commit()

    def start_session(session: Session, user: User, response: Response):
        token, digest = security.new_token()
        session.add(SessionToken(token_hash=digest, user_id=user.id,
                                 expires_at=time.time() + security.SESSION_SECONDS))
        session.commit()
        response.set_cookie(COOKIE, token, max_age=security.SESSION_SECONDS, httponly=True,
                            samesite="strict", secure=secure_cookie)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "llm_configured": bool(os.getenv("LLM_BASE_URL"))}

    @app.post("/api/auth/register", status_code=201)
    def register(body: Credentials, response: Response, session: Session = Depends(db)):
        user = User(email=body.email.lower(), password_hash=security.hash_password(body.password))
        session.add(user)
        try:
            session.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "That email is already registered") from exc
        start_session(session, user, response)
        log(session, user.id, "register")
        return {"email": user.email}

    @app.post("/api/auth/login")
    def login(body: Credentials, response: Response, session: Session = Depends(db)):
        user = session.scalar(select(User).where(User.email == body.email.lower()))
        # Hash even for unknown emails so response time does not reveal which accounts exist.
        valid = security.verify_password(body.password, user.password_hash if user else dummy_hash)
        if user is None or not valid:
            raise HTTPException(401, "Wrong email or password")
        start_session(session, user, response)
        log(session, user.id, "login")
        return {"email": user.email}

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, response: Response, session: Session = Depends(db)):
        record = session.get(SessionToken, security.token_hash(request.cookies.get(COOKIE, "")))
        if record:
            session.delete(record)
            session.commit()
        response.delete_cookie(COOKIE)

    @app.get("/api/me")
    def me(user: User = Depends(current_user)):
        return {"email": user.email}

    def summary(project: Project) -> dict:
        data = project.analysis
        return {"id": project.id, "name": project.name, "created_at": project.created_at.isoformat(),
                "files": len(data["files"]), "symbols": len(data["symbols"]), "edges": len(data["edges"]),
                "languages": data["languages"]}

    @app.get("/api/projects")
    def list_projects(user: User = Depends(current_user), session: Session = Depends(db)):
        rows = session.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.id.desc()))
        return [summary(p) for p in rows]

    # Plain `def`: FastAPI runs it in a worker thread, so parsing does not block the event loop.
    @app.post("/api/projects", status_code=201)
    def create_project(name: str = Form(min_length=1, max_length=100), archive: UploadFile = File(),
                       user: User = Depends(current_user), session: Session = Depends(db)):
        count = session.scalar(select(func.count()).select_from(Project).where(Project.user_id == user.id))
        if count >= MAX_PROJECTS:
            raise HTTPException(409, "Project limit reached")
        started = time.perf_counter()
        try:
            files = read_archive(archive.file.read(MAX_ARCHIVE_BYTES + 1))
        except IngestError as exc:
            raise HTTPException(422, str(exc)) from exc
        analysis = analyze(files)
        if len(analysis["chunks"]) > MAX_CHUNKS:
            raise HTTPException(422, "Repository exceeds the indexing limit")
        project = Project(user_id=user.id, name=name, analysis=analysis)
        session.add(project)
        session.commit()
        log(session, user.id, "index", name, round((time.perf_counter() - started) * 1000, 1))
        return summary(project)

    @app.get("/api/projects/{project_id}")
    def get_project(project: Project = Depends(owned)):
        data = project.analysis
        return {**summary(project), "file_list": data["files"], "symbol_list": data["symbols"],
                "edge_list": data["edges"]}

    @app.delete("/api/projects/{project_id}", status_code=204)
    def delete_project(project: Project = Depends(owned), session: Session = Depends(db)):
        user_id, name = project.user_id, project.name
        session.delete(session.get(Project, project.id))
        session.commit()
        index_for.cache_clear()
        log(session, user_id, "delete", name)

    @app.get("/api/projects/{project_id}/search")
    def search(q: str, project: Project = Depends(owned), session: Session = Depends(db)):
        started = time.perf_counter()
        hits = index_for(project.id, project.created_at.isoformat()).search(q[:500])
        latency = round((time.perf_counter() - started) * 1000, 1)
        log(session, project.user_id, "search", q, latency)
        return {"results": hits, "latency_ms": latency}

    @app.post("/api/projects/{project_id}/ask")
    def ask(body: Question, project: Project = Depends(owned), session: Session = Depends(db)):
        hits = index_for(project.id, project.created_at.isoformat()).search(body.question, limit=6)
        result = answer(body.question, hits)
        log(session, project.user_id, "ask", body.question, result["latency_ms"], result["tokens"])
        return result

    @app.get("/api/activity")
    def activity(user: User = Depends(current_user), session: Session = Depends(db)):
        rows = session.scalars(select(Event).where(Event.user_id == user.id).order_by(Event.id.desc())
                               .limit(100))
        return [{"id": e.id, "action": e.action, "detail": e.detail, "latency_ms": e.latency_ms,
                 "tokens": e.tokens, "at": e.created_at.isoformat()} for e in rows]

    static = Path(static_dir or os.getenv("STATIC_DIR", "frontend/dist"))
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="web")
    return app
