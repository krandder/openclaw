import type { Task } from "@/api/taskcore";
import ActionMenu, { type ActionRequest } from "@/components/ActionMenu";
import AgentBadge from "@/components/AgentBadge";
import PriorityBadge from "@/components/PriorityBadge";
import StatusBadge from "@/components/StatusBadge";

interface TaskHeaderProps {
  task: Task;
  actionBusy?: boolean;
  isRunning?: boolean;
  onBack: () => void;
  onAction: (request: ActionRequest) => Promise<void>;
}

export default function TaskHeader({
  task,
  actionBusy = false,
  isRunning = false,
  onBack,
  onAction,
}: TaskHeaderProps) {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="text-sm text-slate-600 hover:text-slate-900"
        >
          {"<- Back to Tasks"}
        </button>
        <ActionMenu task={task} busy={actionBusy} onSelect={onAction} />
      </div>

      <div className="space-y-2 rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold text-slate-900">
            T{task.id} {task.title}
          </h1>
          {isRunning ? <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-blue-500" title="Active run" /> : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge terminal={task.terminal} phase={task.phase} condition={task.condition} />
          <PriorityBadge priority={task.metadata.priority} />
          <AgentBadge agent={(task.metadata.assignee as string | undefined) ?? null} />
        </div>
      </div>
    </div>
  );
}
