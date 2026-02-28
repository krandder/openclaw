interface AgentBadgeProps {
  agent: string | null | undefined;
}

const PALETTE = [
  "bg-sky-100 text-sky-900 border-sky-200",
  "bg-emerald-100 text-emerald-900 border-emerald-200",
  "bg-indigo-100 text-indigo-900 border-indigo-200",
  "bg-fuchsia-100 text-fuchsia-900 border-fuchsia-200",
  "bg-amber-100 text-amber-900 border-amber-200",
];

function colorForAgent(agent: string): string {
  let hash = 0;
  for (let i = 0; i < agent.length; i += 1) {
    hash = (hash + agent.charCodeAt(i)) % PALETTE.length;
  }
  return PALETTE[hash] ?? PALETTE[0];
}

export default function AgentBadge({ agent }: AgentBadgeProps) {
  const label = agent && agent.trim().length > 0 ? agent : "unassigned";
  return (
    <span
      className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${colorForAgent(label)}`}
      title={label}
    >
      {label}
    </span>
  );
}
