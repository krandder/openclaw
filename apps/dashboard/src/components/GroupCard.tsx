import type { CommsGroupChat } from "@/types/comms";

interface GroupCardProps {
  group: CommsGroupChat;
}

export default function GroupCard({ group }: GroupCardProps) {
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-base font-semibold text-slate-900">{group.name}</h3>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">{group.type}</span>
      </div>
      <p className="mt-2 text-sm text-slate-600">
        Group ID:
        <code className="ml-1 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-800">{group.groupId}</code>
      </p>
    </article>
  );
}
