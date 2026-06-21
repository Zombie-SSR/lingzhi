export type EmotionScores = Record<
  "joy" | "calm" | "sadness" | "anxiety" | "anger" | "loneliness" | "excitement" | "confusion",
  number
>;

export interface Emotion {
  label: string;
  explanation: string;
  intensity: number;
  valence: number;
  arousal: number;
  keywords: string[];
  scores: EmotionScores;
  safety: "normal" | "concern" | "crisis";
  source: "openai" | "anthropic" | "fallback";
  warning?: string;
}

export type Provider = "openai" | "anthropic";

export interface ProviderOption {
  id: Provider;
  label: string;
  model: string;
  configured: boolean;
}

export interface ProvidersResponse {
  default_provider: Provider;
  providers: ProviderOption[];
}

export interface Match {
  status: "waiting" | "matched";
  queue_seconds: number;
  session_id?: string;
  score?: number;
  reason?: string;
  partner?: {
    client_id: string;
    nickname: string;
    emotion_label: string;
    kind: "person" | "demo";
  };
}

export interface ChatMessage {
  id: string;
  session_id: string;
  sender_id: string;
  sender_name: string;
  content: string;
  created_at: string;
  system: boolean;
}

export interface SessionClosedEvent {
  event: "session_closed";
  session_id: string;
  actor_id: string;
  message: string;
  created_at: string;
}

export interface LeaveSessionResponse {
  session_id: string;
  status: "closed";
  all_departed: boolean;
}

export interface Session {
  session_id: string;
  status: "active" | "closed";
  partner: NonNullable<Match["partner"]>;
  score: number;
  reason: string;
  messages: ChatMessage[];
}
