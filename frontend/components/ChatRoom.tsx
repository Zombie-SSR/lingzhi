"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { leaveSession, leaveSessionOnUnload, sendMessage, websocketUrl } from "../lib/api";
import { ChatMessage, Session, SessionClosedEvent } from "../lib/types";

export default function ChatRoom({ session, clientId, onExit }: { session: Session; clientId: string; onExit: () => void }) {
  const [messages, setMessages] = useState(session.messages);
  const [draft, setDraft] = useState("");
  const [connected, setConnected] = useState(false);
  const [sending, setSending] = useState(false);
  const [closedNotice, setClosedNotice] = useState(session.status === "closed" ? "本次对话已经关闭。" : "");
  const [exitError, setExitError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const leavingRef = useRef(false);

  useEffect(() => {
    const socket = new WebSocket(websocketUrl(session.session_id, clientId));
    socket.onopen = () => setConnected(true);
    socket.onclose = () => setConnected(false);
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data) as ChatMessage | SessionClosedEvent;
      if ("event" in payload && payload.event === "session_closed") {
        if (payload.actor_id !== clientId) setClosedNotice(payload.message);
        setConnected(false);
        return;
      }
      const message = payload as ChatMessage;
      setMessages((current) => current.some((item) => item.id === message.id) ? current : [...current, message]);
    };
    return () => socket.close();
  }, [clientId, session.session_id]);

  useEffect(() => {
    const warnBeforeLeaving = (event: BeforeUnloadEvent) => {
      if (leavingRef.current) return;
      event.preventDefault();
      event.returnValue = "";
    };
    const leavePage = () => {
      if (leavingRef.current) return;
      leavingRef.current = true;
      leaveSessionOnUnload(session.session_id, clientId);
    };
    window.addEventListener("beforeunload", warnBeforeLeaving);
    window.addEventListener("pagehide", leavePage);
    return () => {
      window.removeEventListener("beforeunload", warnBeforeLeaving);
      window.removeEventListener("pagehide", leavePage);
    };
  }, [clientId, session.session_id]);

  useEffect(() => bottomRef.current?.scrollIntoView({ behavior: "smooth" }), [messages]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || sending) return;
    setSending(true);
    setDraft("");
    try {
      const sent = await sendMessage(session.session_id, clientId, content);
      if (!connected) setMessages((current) => [...current, sent]);
    } catch {
      setDraft(content);
    } finally {
      setSending(false);
    }
  }

  async function exitChat() {
    const confirmed = window.confirm("退出后将无法返回这个对话，聊天内容也不会恢复。确认退出吗？");
    if (!confirmed) return;
    leavingRef.current = true;
    setExitError("");
    try {
      await leaveSession(session.session_id, clientId);
      onExit();
    } catch {
      leavingRef.current = false;
      setExitError("退出失败，请检查网络后重试。");
    }
  }

  return (
    <section className="chat-shell">
      <header className="chat-header">
        <div className="avatar">{session.partner.nickname.slice(0, 1)}</div>
        <div className="partner-info">
          <strong>{session.partner.nickname}</strong>
          <span><i className={connected ? "online" : ""} /> {connected ? "匿名连接中" : "正在重连"}</span>
        </div>
        <div className="match-chip">同频 {Math.round(session.score * 100)}%</div>
        <button className="exit-button" onClick={exitChat}>退出</button>
      </header>
      <div className="match-context">
        <span>{session.partner.emotion_label}</span>
        <p>{session.reason}</p>
        {session.partner.kind === "demo" && <b>演示搭档</b>}
      </div>
      <div className="messages" aria-live="polite">
        {messages.map((message) => message.system ? (
          <div className="system-message" key={message.id}>{message.content}</div>
        ) : (
          <article className={`message ${message.sender_id === clientId ? "mine" : "theirs"}`} key={message.id}>
            <small>{message.sender_id === clientId ? "我" : message.sender_name}</small>
            <div>{message.content}</div>
            <time>{new Date(message.created_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}</time>
          </article>
        ))}
        <div ref={bottomRef} />
      </div>
      {closedNotice ? (
        <div className="closed-panel">
          <div><strong>对话已关闭</strong><span>{closedNotice}</span></div>
          <button onClick={exitChat}>返回最初页面</button>
        </div>
      ) : (
        <form className="composer" onSubmit={submit}>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            placeholder="说点什么，此刻不必组织得很完美…"
            maxLength={1000}
            rows={1}
          />
          <button disabled={!draft.trim() || sending} aria-label="发送">↑</button>
        </form>
      )}
      {exitError && <p className="chat-error">{exitError}</p>}
      <footer className="privacy-note">不交换真实身份 · 不保存到浏览器 · 遇到不适请及时退出</footer>
    </section>
  );
}
