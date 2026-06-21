import asyncio

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .emotion import analyze_emotion
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    LeaveSessionResponse,
    MatchRequest,
    MatchResponse,
    Message,
    ProviderOption,
    ProvidersResponse,
    SendMessageRequest,
    SessionResponse,
)
from .store import store


settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "provider": settings.llm_provider}


@app.get("/api/providers", response_model=ProvidersResponse)
async def providers() -> ProvidersResponse:
    default = settings.llm_provider if settings.llm_provider in ("openai", "anthropic") else "anthropic"
    return ProvidersResponse(
        default_provider=default,
        providers=[
            ProviderOption(
                id="openai",
                label="OpenAI",
                model=settings.openai_model,
                configured=bool(settings.openai_api_key),
            ),
            ProviderOption(
                id="anthropic",
                label="Anthropic",
                model=settings.anthropic_model,
                configured=bool(settings.anthropic_api_key),
            ),
        ],
    )


@app.post("/api/emotions/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    try:
        request_settings = settings.model_copy(update={"llm_provider": request.provider}) if request.provider else settings
        emotion = await analyze_emotion(request.text, request_settings)
        analysis_id = await store.save_analysis(request.client_id, emotion, request.text)
        return AnalyzeResponse(analysis_id=analysis_id, emotion=emotion)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"情绪分析失败：{exc}") from exc


@app.post("/api/matches", response_model=MatchResponse)
async def create_match(request: MatchRequest) -> MatchResponse:
    try:
        return await store.match(
            request.client_id,
            settings.match_fallback_seconds,
            settings.match_min_score,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: str, client_id: str = Query(...)) -> SessionResponse:
    try:
        return await store.get_session(session_id, client_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/sessions/{session_id}/messages", response_model=Message)
async def send_message(session_id: str, request: SendMessageRequest) -> Message:
    try:
        message = await store.add_message(session_id, request.client_id, request.content)
        await store.broadcast(session_id, message)
        if store.sessions[session_id].demo:
            asyncio.create_task(_send_demo_reply(session_id, request.client_id))
        return message
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/sessions/{session_id}/leave", response_model=LeaveSessionResponse)
async def leave_session(session_id: str, client_id: str = Query(...)) -> LeaveSessionResponse:
    try:
        response, event = await store.leave_session(session_id, client_id)
        if event:
            await store.broadcast(session_id, event)
        if response.all_departed:
            await store.close_session_sockets(session_id)
        return response
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


async def _send_demo_reply(session_id: str, client_id: str) -> None:
    await asyncio.sleep(1.1)
    try:
        reply = await store.demo_reply(session_id, client_id)
    except ValueError:
        return
    if reply:
        await store.broadcast(session_id, reply)


@app.websocket("/api/ws/{session_id}")
async def chat_socket(websocket: WebSocket, session_id: str, client_id: str = Query(...)) -> None:
    session = store.sessions.get(session_id)
    if not session or client_id not in session.members or session.status != "active":
        await websocket.close(code=4404)
        return
    await store.connect(session_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        store.disconnect(session_id, websocket)
