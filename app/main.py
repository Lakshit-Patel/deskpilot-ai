import os
import secrets
from typing import Annotated

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.agent.workflow import Reply, Request as ChatRequest, chat
from app.security.identity import EMPLOYEES, employee, sign, verify
from app.voice import service

load_dotenv()
app = FastAPI(debug=False)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    employee_code: str = Field(pattern=r"^E10[1-5]$")
    demo_password: str = Field(min_length=1, max_length=256, repr=False)


class Token(BaseModel):
    access_token: str
    token_type: str = "Bearer"


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Invalid request."}, status_code=422)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/demo/token")
def demo(login: Login, response: Response) -> Token:
    if os.getenv("DESKPILOT_ENV") != "development" or os.getenv("ENABLE_DEMO_AUTH") != "1":
        raise HTTPException(404, "Unavailable")
    password = os.getenv("DEMO_PASSWORD", "")
    if password and password in (os.getenv("JWT_SECRET"), os.getenv("MCP_SHARED_SECRET")):
        raise HTTPException(503, "Demo authentication unavailable")
    if (len(password.strip()) < 16 or login.employee_code not in EMPLOYEES
            or not secrets.compare_digest(password.encode(), login.demo_password.encode())):
        raise HTTPException(401, "Authentication failed")
    response.headers["Cache-Control"] = "no-store"
    try:
        return Token(access_token=sign(login.employee_code, "deskpilot-api", "JWT_SECRET", 600))
    except RuntimeError:
        raise HTTPException(503, "Authentication unavailable") from None


def authenticated(request: Request) -> str:
    try:
        values = request.headers.getlist("authorization")
        if len(values) != 1:
            raise ValueError
        return verify(values[0])
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"}) from None
    except RuntimeError:
        raise HTTPException(503, "Authentication unavailable") from None


@app.post("/voice/transcribe")
async def transcribe(request: Request, subject: Annotated[str, Depends(authenticated)],
                     response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    return await service.transcribe(request)


@app.post("/voice/speak", response_class=Response, openapi_extra={
    "requestBody": {"required": True, "content": {
        "application/json": {"schema": service.SpeechRequest.model_json_schema()}
    }}
})
async def speak(request: Request, subject: Annotated[str, Depends(authenticated)]) -> Response:
    return await service.speak(subject, request)


@app.post("/chat")
async def respond(body: ChatRequest, subject: Annotated[str, Depends(authenticated)],
                  response: Response) -> Reply:
    context = employee.set(subject)
    response.headers["Cache-Control"] = "no-store"
    try:
        reply = await chat(body)
        if reply.status == "ok":
            reply.speech_ref = service.remember(subject, reply.answer)
        return reply
    except Exception:
        response.status_code = 503
        return Reply(status="error", route="error",
                     answer="Service unavailable. Check existing tickets before retrying a write.")
    finally:
        employee.reset(context)
