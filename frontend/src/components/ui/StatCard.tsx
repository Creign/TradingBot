// A single headline metric tile. `tone` colours the value for P&L context.
export function StatCard({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "default" | "profit" | "loss";
}) {
  const valueColor =
    tone === "profit" ? "text-profit" : tone === "loss" ? "text-loss" : "text-white";
  return (
    <div className="rounded-lg border border-border bg-bg-card p-5">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-2 font-mono text-2xl font-semibold ${valueColor}`}>
        {value}
      </p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </div>
  );
}
