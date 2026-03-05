import { useEffect, useRef } from "react";

type PollCallback = () => void | Promise<void>;

/**
 * Polls a callback at a fixed interval with an immediate first call.
 * Pass a `key` (e.g. the task id) to restart the polling cycle immediately
 * when the key changes — without this, navigating between entities would
 * wait for the next interval tick before fetching.
 */
export function usePolling(callback: PollCallback, intervalMs: number, enabled = true, key?: unknown): void {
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, intervalMs, key]);
}
