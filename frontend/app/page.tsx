"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import ChatRoom from "../components/ChatRoom";
import EmotionCard from "../components/EmotionCard";
import { analyze, getProviders, getSession, match } from "../lib/api";
import { Emotion, Provider, ProviderOption, Session } from "../lib/types";

type Stage = "input" | "analyzing" | "result" | "matching" | "chat";

const prompts = ["今天发生了一件让我很烦的事…", "我明明很累，却怎么也停不下来…", "有个好消息，很想找人分享…"];
const initialProviders: ProviderOption[] = [
  { id: "openai", label: "OpenAI", model: "gpt-5.5", configured: true },
  { id: "anthropic", label: "Anthropic", model: "claude-haiku-4-5", configured: true },
];

export default function Home() {
  const [clientId, setClientId] = useState("");
  const [text, setText] = useState("");
  const [stage, setStage] = useState<Stage>("input");
  const [emotion, setEmotion] = useState<Emotion | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [waitSeconds, setWaitSeconds] = useState(0);
  const [error, setError] = useState("");
  const [provider, setProvider] = useState<Provider>("anthropic");
  const [providers, setProviders] = useState<ProviderOption[]>(initialProviders);
  const matchingRef = useRef(false);

  useEffect(() => {
    let id = localStorage.getItem("lingzhi_client_id");
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem("lingzhi_client_id", id);
    }
    setClientId(id);
  }, []);

  useEffect(() => {
    getProviders().then((result) => {
      setProviders(result.providers);
      const saved = localStorage.getItem("lingzhi_provider");
      const selected = result.providers.find((item) => item.id === saved && item.configured)
        ?? result.providers.find((item) => item.id === result.default_provider && item.configured)
        ?? result.providers.find((item) => item.configured);
      if (selected) setProvider(selected.id);
    }).catch(() => {
      // Static provider metadata keeps the selector usable if discovery is temporarily unavailable.
    });
  }, []);

  function chooseProvider(value: Provider) {
    setProvider(value);
    localStorage.setItem("lingzhi_provider", value);
  }

  async function submitEmotion(event: FormEvent) {
    event.preventDefault();
    if (!text.trim() || !clientId) return;
    setStage("analyzing");
    setError("");
    try {
      const result = await analyze(clientId, text, provider);
      setEmotion(result);
      setStage("result");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "分析失败，请重试");
      setStage("input");
    }
  }

  const pollMatch = useCallback(async () => {
    if (!clientId || matchingRef.current) return;
    matchingRef.current = true;
    try {
      const result = await match(clientId);
      setWaitSeconds(result.queue_seconds);
      if (result.status === "matched" && result.session_id) {
        const room = await getSession(result.session_id, clientId);
        setSession(room);
        setStage("chat");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "匹配失败，请重试");
      setStage("result");
    } finally {
      matchingRef.current = false;
    }
  }, [clientId]);

  useEffect(() => {
    if (stage !== "matching") return;
    pollMatch();
    const timer = window.setInterval(pollMatch, 2000);
    return () => window.clearInterval(timer);
  }, [stage, pollMatch]);

  function startMatching() {
    setError("");
    setStage("matching");
  }

  function reset(newIdentity = false) {
    if (newIdentity) {
      const id = crypto.randomUUID();
      localStorage.setItem("lingzhi_client_id", id);
      setClientId(id);
    }
    setText("");
    setEmotion(null);
    setSession(null);
    setWaitSeconds(0);
    setError("");
    setStage("input");
  }

  if (stage === "chat" && session) {
    return <main className="chat-page"><ChatRoom session={session} clientId={clientId} onExit={() => reset()} /></main>;
  }

  return (
    <main className="page">
      <div className="ambient one" /><div className="ambient two" />
      <nav className="nav">
        <div className="brand"><span>聆</span><strong>聆知</strong><small>LINGZHI</small></div>
        <button className="demo-reset" onClick={() => reset(true)}>新身份演示</button>
      </nav>

      <div className="flow-dots" aria-label="当前进度">
        {["感受", "理解", "同频", "对话"].map((label, index) => {
          const order = { input: 0, analyzing: 1, result: 1, matching: 2, chat: 3 }[stage];
          return <span className={index <= order ? "active" : ""} key={label}><i />{label}</span>;
        })}
      </div>

      {(stage === "input" || stage === "analyzing") && (
        <section className="hero">
          <div className="hero-copy">
            <p className="overline">EMOTION FIRST, IDENTITY LATER</p>
            <h1>先被情绪理解，<br />再遇见<span>同频</span>的人。</h1>
            <p className="subcopy">不看身份、位置与关系链。写下此刻真实的感受，AI 会理解其中的情绪色彩，为你连接状态相近的匿名旅人。</p>
            <div className="trust-list"><span>匿名身份</span><span>AI 情绪理解</span><span>实时同频匹配</span></div>
          </div>
          <form className="feeling-box" onSubmit={submitEmotion}>
            <div className="box-heading"><span>01</span><div><strong>此刻，你感觉怎么样？</strong><small>不必准确描述，想到什么就写什么</small></div></div>
            <div className="provider-picker">
              <div className="provider-title"><span>选择分析模型</span><small>每次分析独立生效</small></div>
              <div className="provider-options" role="group" aria-label="情绪分析模型">
                {providers.map((option) => (
                  <button
                    type="button"
                    className={provider === option.id ? "selected" : ""}
                    aria-pressed={provider === option.id}
                    disabled={!option.configured || stage === "analyzing"}
                    onClick={() => chooseProvider(option.id)}
                    key={option.id}
                  >
                    <i>{option.id === "openai" ? "O" : "A"}</i>
                    <span><strong>{option.label}</strong><small>{option.model}</small></span>
                    <em>{option.configured ? "可用" : "未配置"}</em>
                  </button>
                ))}
              </div>
            </div>
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="比如：最近好像什么都提不起劲，身边也没人能说…"
              maxLength={1000}
              disabled={stage === "analyzing"}
            />
            <div className="text-meta"><span>内容仅用于本次情绪匹配</span><b>{text.length} / 1000</b></div>
            {error && <p className="error">{error}</p>}
            <button className="primary" disabled={text.trim().length < 2 || stage === "analyzing"}>
              {stage === "analyzing" ? <><i className="spinner" /> 正在理解你的情绪</> : <>让 AI 听见此刻 <span>→</span></>}
            </button>
            <div className="prompt-row">
              {prompts.map((prompt) => <button type="button" onClick={() => setText(prompt)} key={prompt}>{prompt}</button>)}
            </div>
          </form>
        </section>
      )}

      {stage === "result" && emotion && (
        <section className="result-view">
          <header><p className="overline">EMOTION PORTRAIT</p><h1>这就是你此刻的<span>情绪色彩</span></h1></header>
          <EmotionCard emotion={emotion} />
          {emotion.safety !== "normal" && (
            <aside className={`safety ${emotion.safety}`}>
              <strong>你不必独自承受</strong>
              <p>这段文字里有较强的痛苦信号。这里不是医疗或危机干预服务；若你可能立即伤害自己或他人，请联系当地急救、可信任的人或专业危机支持。</p>
            </aside>
          )}
          {error && <p className="error centered">{error}</p>}
          <div className="result-actions">
            <button className="secondary" onClick={() => setStage("input")}>重新说说</button>
            <button className="primary" onClick={startMatching}>寻找同频的人 <span>→</span></button>
          </div>
        </section>
      )}

      {stage === "matching" && emotion && (
        <section className="matching-view">
          <div className="radar"><i /><i /><i /><div>{Math.min(99, 62 + waitSeconds * 2)}<small>%</small></div></div>
          <p className="overline">FINDING YOUR FREQUENCY</p>
          <h1>正在寻找与你<span>同频</span>的人</h1>
          <p>以「{emotion.label}」为主坐标，比较情绪分布、浓度与唤醒程度</p>
          <div className="match-stats"><span><b>{waitSeconds}s</b>等待时间</span><span><b>8 维</b>情绪向量</span><span><b>匿名</b>身份连接</span></div>
          <small className="fallback-note">只连接同频度达到 72% 的用户；超过约 12 秒仍无合适对象，将接入有明确标识的演示搭档</small>
          <button className="text-button" onClick={() => setStage("result")}>取消匹配</button>
        </section>
      )}

      <footer className="site-footer"><span>聆知不是心理医疗服务</span><span>·</span><span>尊重表达，保护边界</span></footer>
    </main>
  );
}
