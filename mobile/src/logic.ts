// Pure helpers for the TapAid mobile app. Same input -> same output, so each one has a unit test.

export type Label = "urgent" | "needs_check" | "likely_false_alarm";

export interface Incident {
  id: number;
  title: string;
  line: string;
  device_id: string;
  label: Label;
  final_label: Label | null;
  escalation: string;
  reason: string;
  summary_sms: string;
  source: "agent" | "rules";
  verdict: "pending" | "approved" | "overridden";
  activity: string | null;
  map: string;
  received_at: number;
  decided_at: number | null;
}

export const LABELS: Record<Label, string> = {
  urgent: "Urgent",
  needs_check: "Needs check",
  likely_false_alarm: "Likely false alarm",
};

export const LABEL_COLORS: Record<Label, string> = {
  urgent: "#C62828",
  needs_check: "#B26A00",
  likely_false_alarm: "#2E7D6B",
};

export const ESCALATIONS: Record<string, string> = {
  emergency_handoff: "Phone emergency services (150 / 15)",
  checkin_call: "Call the wearer",
  notify_family: "Update the family",
  log_only: "Log only",
};

export const SCENARIOS: Record<string, string> = {
  real_fall: "Real fall",
  fall_got_up: "Fall, got up",
  fall_cancelled: "Fall cancelled",
  sos: "SOS",
  hr_high: "High heart rate",
  spo2_low: "Low SpO2",
  battery_low: "Battery low",
};

/** Clean up the server address typed on the sign-in screen. Returns null if it is not a usable URL. */
export function normalizeServerUrl(input: string): string | null {
  let url = input.trim().replace(/\/+$/, "");
  if (!url) return null;
  if (!/^https?:\/\//i.test(url)) url = "https://" + url;
  return /^https?:\/\/[^\s/]+\.[^\s]+$|^https?:\/\/(localhost|\d+\.\d+\.\d+\.\d+)(:\d+)?$/i.test(url) ? url : null;
}

/** Labels the caregiver can switch to (every label except the agent's). */
export function otherLabels(current: Label): Label[] {
  return (Object.keys(LABELS) as Label[]).filter((l) => l !== current);
}

/** Label shown on a card: the caregiver's final label once decided, the agent's label before. */
export function shownLabel(i: Incident): Label {
  return i.verdict !== "pending" && i.final_label ? i.final_label : i.label;
}

/** Urgent incidents that were not in the previous list: the phone vibrates for these. */
export function newUrgentIds(previous: Incident[], current: Incident[]): number[] {
  const seen = new Set(previous.map((i) => i.id));
  return current.filter((i) => i.label === "urgent" && i.verdict === "pending" && !seen.has(i.id)).map((i) => i.id);
}

/** "3 min ago", "2 h ago" or a date, from a unix time in seconds. */
export function timeAgo(unixSeconds: number, nowMs: number = Date.now()): string {
  const s = Math.max(0, Math.round(nowMs / 1000 - unixSeconds));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(unixSeconds * 1000).toISOString().slice(0, 10);
}

/** Text under the card once the caregiver decided. */
export function verdictText(i: Incident): string {
  if (i.verdict === "approved") return "Approved";
  if (i.verdict === "overridden") return `Changed from ${LABELS[i.label]} to ${LABELS[shownLabel(i)]}`;
  return "Waiting for your decision";
}
