"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

// Nav items map to the planned frontend pages (Steps 12–14).
// Pages not yet built still link so the nav is complete; they 404 until added.
const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "▦" },
  { href: "/strategy", label: "Strategy", icon: "⚙" },
  { href: "/trades", label: "Trades", icon: "≣" },
  { href: "/performance", label: "Performance", icon: "📈" },
  { href: "/backtest", label: "Backtest", icon: "⟲" },
  { href: "/settings", label: "Settings", icon: "⚙" },
  { href: "/kill-switch", label: "Kill Switch", icon: "⏻", danger: true },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-56 shrink-0 border-r border-border bg-bg-card px-3 py-5">
      <div className="mb-8 px-2">
        <h1 className="text-lg font-bold tracking-tight text-white">
          Trading<span className="text-accent">Bot</span>
        </h1>
        <p className="mt-0.5 text-xs text-muted">BTCUSDT · Mean Reversion</p>
      </div>

      <nav className="space-y-1">
        {NAV.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={[
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-accent-muted text-white"
                  : item.danger
                  ? "text-loss hover:bg-bg-hover"
                  : "text-muted hover:bg-bg-hover hover:text-gray-200",
              ].join(" ")}
            >
              <span className="w-4 text-center">{item.icon}</span>
              {item.label}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
