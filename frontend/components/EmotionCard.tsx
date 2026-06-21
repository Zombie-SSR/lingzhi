import { Emotion } from "../lib/types";

const scoreNames: Record<string, string> = {
  joy: "喜悦",
  calm: "平静",
  sadness: "低落",
  anxiety: "焦虑",
  anger: "愤怒",
  loneliness: "孤独",
  excitement: "兴奋",
  confusion: "迷茫",
};

export default function EmotionCard({ emotion }: { emotion: Emotion }) {
  const topScores = Object.entries(emotion.scores)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);
  const source = emotion.source === "fallback" ? "本地降级分析" : `${emotion.source} AI`;

  return (
    <section className="emotion-card">
      <div className="emotion-aura" style={{ "--intensity": emotion.intensity } as React.CSSProperties}>
        <span>{Math.round(emotion.intensity * 100)}</span>
        <small>情绪浓度</small>
      </div>
      <div className="emotion-content">
        <div className="eyebrow-row">
          <span className="eyebrow">你的此刻</span>
          <span className={`source ${emotion.source === "fallback" ? "fallback" : ""}`}>{source}</span>
        </div>
        <h2>{emotion.label}</h2>
        <p>{emotion.explanation}</p>
        <div className="keywords">
          {emotion.keywords.map((word) => <span key={word}>#{word}</span>)}
        </div>
        <div className="score-list">
          {topScores.map(([name, score]) => (
            <div className="score-row" key={name}>
              <span>{scoreNames[name]}</span>
              <i><b style={{ width: `${Math.round(score * 100)}%` }} /></i>
              <em>{Math.round(score * 100)}</em>
            </div>
          ))}
        </div>
        <div className="coordinates">
          <span>情绪方向 <b>{emotion.valence >= 0 ? "偏正向" : "偏负向"}</b></span>
          <span>唤醒程度 <b>{Math.round(emotion.arousal * 100)}%</b></span>
        </div>
        {emotion.warning && <p className="warning">{emotion.warning}</p>}
      </div>
    </section>
  );
}

