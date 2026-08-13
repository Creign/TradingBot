import type { BotStateValue } from "@/types";

const STYLES: Record<BotStateValue, string> = {
  running: "bg-profit/15 text-profit border-profit/30",
  stopped: "bg-muted/15 text-muted border-muted/30",
  paused: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",
  error: "bg-loss/15 text-loss border-loss/30",
};

export function StateBadge({ state }: { state: BotStateValue }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${STYLES[state]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {state.toUpperCase()}
    </span>
  );
}
