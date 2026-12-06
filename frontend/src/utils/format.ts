export function formatNumber(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "0";
  return new Intl.NumberFormat().format(n);
}

export function formatRelativeTime(unixSeconds: number | null | undefined): string {
  if (!unixSeconds || unixSeconds <= 0) return "Never";
  const now = Math.floor(Date.now() / 1000);
  const diff = Math.max(0, now - Math.floor(unixSeconds));
  if (diff < 15) return "Just now";
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

export function formatPauseCountdown(pausedUntil: number | null | undefined): string {
  if (!pausedUntil) return "Blocked until resumed";
  const now = Math.floor(Date.now() / 1000);
  const remaining = pausedUntil - now;
  if (remaining <= 0) return "Resuming...";
  const hours = Math.floor(remaining / 3600);
  const mins = Math.ceil((remaining % 3600) / 60);
  if (hours > 0) {
    return `${hours}h ${mins}m left`;
  }
  return `${mins}m left`;
}

export function formatClockTime(unixSeconds: number): string {
  if (!unixSeconds) return "";
  return new Date(unixSeconds * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}
