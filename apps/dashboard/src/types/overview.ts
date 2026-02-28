export interface Workstream {
  id: string;
  name: string;
  total: number;
  done: number;
  active: number;
  blocked: number;
  lastActivity: number;
  progress: number;
}

export interface StatusCounts {
  running: number;
  ready: number;
  review: number;
  blocked: number;
  failed: number;
  done: number;
  canceled: number;
  total: number;
}
