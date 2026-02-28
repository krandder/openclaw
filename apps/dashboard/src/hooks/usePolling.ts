import { useEffect, useRef } from "react";

type PollCallback = () => void | Promise<void>;

export function usePolling(callback: PollCallback, intervalMs: number, enabled = true): void {
  const callbackRef = useRef<PollCallback>(callback);

  useEffect(() => {
    callbackRef.current = callback;
  }, [callback]);

  useEffect(() => {
    if (!enabled || intervalMs <= 0) {
      return;
    }

    const run = () => {
      void Promise.resolve(callbackRef.current()).catch(() => {
        // polling callers own error state
      });
    };

    run();
    const intervalId = window.setInterval(run, intervalMs);
    return () => window.clearInterval(intervalId);
  }, [enabled, intervalMs]);
}
