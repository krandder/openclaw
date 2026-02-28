import { useCallback, useRef, useState } from "react";
import { getHealth, listTasksFull, type HealthResponse, type Task } from "@/api/taskcore";
import { getRuntime, type RuntimeResponse } from "@/api/dashboard";
import { usePolling } from "@/hooks/usePolling";

interface UseTasksOptions {
  pollMs?: number;
  enabled?: boolean;
}

interface UseTasksState {
  tasks: Task[];
  health: HealthResponse | null;
  runtime: RuntimeResponse | null;
  loading: boolean;
  error: string | null;
  lastUpdatedAt: number | null;
  refresh: () => Promise<void>;
}

export function useTasks(options: UseTasksOptions = {}): UseTasksState {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [runtime, setRuntime] = useState<RuntimeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);
  const hasLoadedRef = useRef(false);

  const refresh = useCallback(async () => {
    if (!hasLoadedRef.current) {
      setLoading(true);
    }

    try {
      const [tasksResponse, healthResponse] = await Promise.all([listTasksFull(), getHealth()]);

      setTasks(tasksResponse.tasks);
      setHealth(healthResponse);
      setError(null);

      try {
        const runtimeResponse = await getRuntime();
        setRuntime(runtimeResponse);
      } catch {
        setRuntime(null);
      }

      setLastUpdatedAt(Date.now());
      hasLoadedRef.current = true;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  usePolling(refresh, options.pollMs ?? 30_000, options.enabled ?? true);

  return {
    tasks,
    health,
    runtime,
    loading,
    error,
    lastUpdatedAt,
    refresh,
  };
}
