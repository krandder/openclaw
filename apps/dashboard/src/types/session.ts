export interface SessionStats {
  totalMessages: number;
  inputTokens: number;
  outputTokens: number;
  estimatedCost: number;
  durationMs: number;
}
