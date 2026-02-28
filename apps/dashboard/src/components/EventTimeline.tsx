import type { TaskEvent } from "@/types/events";
import EventEntry from "@/components/EventEntry";

interface EventTimelineProps {
  events: TaskEvent[];
}

export default function EventTimeline({ events }: EventTimelineProps) {
  if (events.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
        No events recorded for this task.
      </div>
    );
  }

  return (
    <section className="space-y-3">
      {events.map((event, index) => (
        <EventEntry key={`${event.type}-${event.ts}-${index}`} event={event} />
      ))}
    </section>
  );
}
