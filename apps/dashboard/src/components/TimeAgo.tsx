import { useEffect, useState } from "react";
import { formatTimeAgo, toDate } from "@/lib/format";

interface TimeAgoProps {
  value: number | string | Date | null | undefined;
}

export default function TimeAgo({ value }: TimeAgoProps) {
  const parsed = toDate(value);
  const parsedTimestamp = parsed?.getTime();
  const [, setTick] = useState(0);

  useEffect(() => {
    if (parsedTimestamp === undefined) {
      return;
    }

    const timer = window.setInterval(() => {
      setTick((current) => current + 1);
    }, 15_000);

    return () => window.clearInterval(timer);
  }, [parsedTimestamp]);

  const text = formatTimeAgo(parsedTimestamp);
  const iso = parsed ? parsed.toISOString() : undefined;

  return (
    <time className="text-sm text-slate-600" dateTime={iso}>
      {text}
    </time>
  );
}
