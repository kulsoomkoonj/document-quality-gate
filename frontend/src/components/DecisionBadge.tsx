import type { Decision } from "../types";

export function DecisionBadge({ value }: { value: Decision | string | null | undefined }) {
  const label = value ?? "pending";
  return <span className={`badge badge-${label}`}>{label}</span>;
}
