// Maps backend enum values to badge color classes and human labels in one place,
// so every page renders status consistently without re-deriving the mapping.

const STATUS_META = {
  open: { label: "open", color: "gray" },
  analyzing: { label: "analyzing", color: "blue" },
  awaiting_approval: { label: "awaiting approval", color: "amber" },
  action_in_progress: { label: "action in progress", color: "blue" },
  resolved: { label: "resolved", color: "green" },
  closed_no_action: { label: "closed", color: "gray" },

  recommended: { label: "recommended", color: "amber" },
  approved: { label: "approved", color: "blue" },
  rejected: { label: "rejected", color: "red" },
  executing: { label: "executing", color: "blue" },
  succeeded: { label: "succeeded", color: "green" },
  failed: { label: "failed", color: "red" },
};

export function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, color: "gray" };
  return <span className={`badge badge-${meta.color}`}>{meta.label}</span>;
}

export function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function shortId(id) {
  return id ? id.slice(0, 8) : "—";
}

export function relativeTime(iso) {
  if (!iso) return "—";
  const then = new Date(iso).getTime();
  const diffSec = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}
