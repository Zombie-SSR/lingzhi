import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import WebSocket

from .emotion import match_reason, similarity
from .schemas import (
    EmotionAnalysis,
    LeaveSessionResponse,
    MatchResponse,
    Message,
    Partner,
    SessionClosedEvent,
    SessionResponse,
)


ADJECTIVES = ("安静", "温柔", "清醒", "微光", "慢热", "自由", "诚恳", "柔软")
NOUNS = ("云朵", "岛屿", "月光", "松林", "海风", "纸船", "灯塔", "星尘")


@dataclass
class UserState:
    client_id: str
    nickname: str
    emotion: EmotionAnalysis | None = None
    analysis_id: str | None = None
    queued_at: datetime | None = None
    session_id: str | None = None
    initial_text: str = ""


@dataclass
class ChatSession:
    id: str
    members: list[str]
    score: float
    reason: str
    demo: bool = False
    status: str = "active"
    messages: list[Message] = field(default_factory=list)
    departed: set[str] = field(default_factory=set)


class MemoryStore:
    def __init__(self) -> None:
        self.users: dict[str, UserState] = {}
        self.sessions: dict[str, ChatSession] = {}
        self.waiting: list[str] = []
        self.sockets: dict[str, set[WebSocket]] = {}
        self.lock = asyncio.Lock()

    def user(self, client_id: str) -> UserState:
        if client_id not in self.users:
            rng = random.Random(client_id)
            self.users[client_id] = UserState(
                client_id=client_id,
                nickname=f"{rng.choice(ADJECTIVES)}{rng.choice(NOUNS)}",
            )
        return self.users[client_id]

    async def save_analysis(self, client_id: str, emotion: EmotionAnalysis, initial_text: str) -> str:
        async with self.lock:
            user = self.user(client_id)
            user.emotion = emotion
            user.initial_text = initial_text.strip()
            user.analysis_id = str(uuid4())
            return user.analysis_id

    async def match(self, client_id: str, fallback_seconds: int, min_score: float) -> MatchResponse:
        async with self.lock:
            user = self.user(client_id)
            if not user.emotion:
                raise ValueError("请先完成情绪分析")
            if user.session_id:
                previous = self.sessions.get(user.session_id)
                if previous and previous.status == "active":
                    return self._match_response(user, previous)
                user.session_id = None

            now = datetime.now(timezone.utc)
            candidates = [
                self.users[cid]
                for cid in self.waiting
                if cid != client_id and self.users[cid].emotion and not self.users[cid].session_id
            ]
            if candidates:
                partner = max(candidates, key=lambda item: similarity(user.emotion, item.emotion))
                score = similarity(user.emotion, partner.emotion)
                if score >= min_score:
                    return self._create_session(user, partner, score)

            if user.queued_at is None:
                user.queued_at = now
                if client_id not in self.waiting:
                    self.waiting.append(client_id)
            seconds = int((now - user.queued_at).total_seconds())
            if seconds >= fallback_seconds:
                return self._create_demo_session(user)
            return MatchResponse(status="waiting", queue_seconds=seconds)

    def _create_session(self, left: UserState, right: UserState, score: float) -> MatchResponse:
        session_id = str(uuid4())
        reason = match_reason(left.emotion, right.emotion)
        session = ChatSession(id=session_id, members=[left.client_id, right.client_id], score=score, reason=reason)
        self.sessions[session_id] = session
        left.session_id = right.session_id = session_id
        left.queued_at = right.queued_at = None
        self.waiting = [cid for cid in self.waiting if cid not in session.members]
        session.messages.extend([
            self._system_message(session_id, "同频连接已建立。下面是你们最初写下的心情。"),
            self._initial_message(session_id, right),
            self._initial_message(session_id, left),
        ])
        return self._match_response(left, session)

    def _create_demo_session(self, user: UserState) -> MatchResponse:
        demo_id = f"demo-{uuid4()}"
        demo = UserState(client_id=demo_id, nickname="微光旅人", emotion=user.emotion)
        self.users[demo_id] = demo
        session_id = str(uuid4())
        reason = "暂时没有在线同频用户，已连接演示搭档保证体验连续"
        session = ChatSession(id=session_id, members=[user.client_id, demo_id], score=0.96, reason=reason, demo=True)
        self.sessions[session_id] = session
        user.session_id = demo.session_id = session_id
        user.queued_at = None
        self.waiting = [cid for cid in self.waiting if cid != user.client_id]
        session.messages.extend([
            self._system_message(session_id, "当前由演示搭档陪你完成聊天流程。真实用户上线后会优先进行真人匹配。"),
            self._initial_message(session_id, user),
            Message(session_id=session_id, sender_id=demo_id, sender_name=demo.nickname, content="我在。你刚才那份心情里，哪一部分最想先说？"),
        ])
        return self._match_response(user, session)

    def _match_response(self, user: UserState, session: ChatSession) -> MatchResponse:
        partner_id = next(member for member in session.members if member != user.client_id)
        partner_user = self.users[partner_id]
        partner = Partner(
            client_id=partner_id,
            nickname=partner_user.nickname,
            emotion_label=partner_user.emotion.label,
            kind="demo" if session.demo else "person",
        )
        return MatchResponse(
            status="matched",
            session_id=session.id,
            score=session.score,
            reason=session.reason,
            partner=partner,
        )

    async def get_session(self, session_id: str, client_id: str) -> SessionResponse:
        session = self.sessions.get(session_id)
        if not session or client_id not in session.members:
            raise KeyError("会话不存在")
        response = self._match_response(self.user(client_id), session)
        return SessionResponse(
            session_id=session.id,
            status=session.status,
            partner=response.partner,
            score=session.score,
            reason=session.reason,
            messages=session.messages,
        )

    async def add_message(self, session_id: str, sender_id: str, content: str) -> Message:
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session or sender_id not in session.members:
                raise KeyError("会话不存在")
            if session.status != "active":
                raise ValueError("会话已经关闭")
            message = Message(
                session_id=session_id,
                sender_id=sender_id,
                sender_name=self.user(sender_id).nickname,
                content=content.strip(),
            )
            session.messages.append(message)
            return message

    async def demo_reply(self, session_id: str, sender_id: str) -> Message | None:
        session = self.sessions.get(session_id)
        if not session or not session.demo or session.status != "active":
            return None
        demo_id = next(member for member in session.members if member != sender_id)
        recent = session.messages[-1].content
        if any(word in recent for word in ("谢谢", "好多了", "晚安")):
            content = "不用急着把一切想明白。能说出来，本身就是一种整理。"
        elif "？" in recent or "?" in recent:
            content = "我可能没有标准答案，但我愿意和你一起把这个问题慢慢拆开。"
        else:
            content = "听起来这件事对你影响不小。发生这些之后，你最希望得到的是理解、陪伴，还是一个办法？"
        return await self.add_message(session_id, demo_id, content)

    async def leave_session(
        self,
        session_id: str,
        client_id: str,
    ) -> tuple[LeaveSessionResponse, SessionClosedEvent | None]:
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session or client_id not in session.members:
                raise KeyError("会话不存在")

            if client_id in session.departed:
                return LeaveSessionResponse(
                    session_id=session_id,
                    all_departed=len(session.departed) == len(session.members),
                ), None

            session.departed.add(client_id)
            user = self.user(client_id)
            if user.session_id == session_id:
                user.session_id = None

            if session.demo:
                for member_id in session.members:
                    if member_id.startswith("demo-"):
                        session.departed.add(member_id)
                        demo_user = self.users.get(member_id)
                        if demo_user and demo_user.session_id == session_id:
                            demo_user.session_id = None

            event = None
            if session.status == "active":
                session.status = "closed"
                notice = "对方已下线，本次对话已关闭。"
                session.messages.append(self._system_message(session_id, notice))
                event = SessionClosedEvent(
                    session_id=session_id,
                    actor_id=client_id,
                    message=notice,
                )
            return LeaveSessionResponse(
                session_id=session_id,
                all_departed=len(session.departed) == len(session.members),
            ), event

    @staticmethod
    def _system_message(session_id: str, content: str) -> Message:
        return Message(session_id=session_id, sender_id="system", sender_name="系统", content=content, system=True)

    @staticmethod
    def _initial_message(session_id: str, user: UserState) -> Message:
        return Message(
            session_id=session_id,
            sender_id=user.client_id,
            sender_name=user.nickname,
            content=user.initial_text or "此刻我还不知道该怎么描述。",
        )

    async def connect(self, session_id: str, socket: WebSocket) -> None:
        await socket.accept()
        self.sockets.setdefault(session_id, set()).add(socket)

    def disconnect(self, session_id: str, socket: WebSocket) -> None:
        self.sockets.get(session_id, set()).discard(socket)

    async def broadcast(self, session_id: str, message: Message | SessionClosedEvent) -> None:
        stale = []
        for socket in self.sockets.get(session_id, set()).copy():
            try:
                await socket.send_json(message.model_dump(mode="json"))
            except RuntimeError:
                stale.append(socket)
        for socket in stale:
            self.disconnect(session_id, socket)

    async def close_session_sockets(self, session_id: str) -> None:
        for socket in self.sockets.get(session_id, set()).copy():
            try:
                await socket.close(code=1000)
            except RuntimeError:
                pass
        self.sockets.pop(session_id, None)


store = MemoryStore()
