export type TaskType = "lesson_extractor" | "content_strategist" | "writer" | "visual_director" | "experience_writer" | "experience_carousel_planner";
export type ProviderName = "ollama" | "openai" | "anthropic";

export interface AIProfile {
  task_type: TaskType;
  provider: ProviderName;
  model: string;
  temperature: number;
  token_limit: number;
  timeout_seconds: number;
  max_retries: number;
  updated_at: string;
}

export interface ProviderStatus {
  name: ProviderName;
  configured: boolean;
  healthy: boolean;
  detail: string;
  models: string[];
}
