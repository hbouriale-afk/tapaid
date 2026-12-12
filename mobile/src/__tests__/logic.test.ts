import { expect, test } from "@jest/globals";
import { Incident, newUrgentIds, normalizeServerUrl, otherLabels, shownLabel, timeAgo, verdictText } from "../logic";

const base: Incident = {
  id: 1, title: "Fall detected", line: "", device_id: "tapaid-demo", label: "urgent", final_label: null,
  escalation: "emergency_handoff", reason: "", summary_sms: "", source: "agent", verdict: "pending",
  activity: "still", map: "", received_at: 1000, decided_at: null,
};

test("normalizeServerUrl adds https and removes the trailing slash", () => {
  expect(normalizeServerUrl(" tapaid.onrender.com/ ")).toBe("https://tapaid.onrender.com");
});

test("normalizeServerUrl rejects text that is not an address", () => {
  expect(normalizeServerUrl("hello")).toBeNull();
});

test("otherLabels leaves out the agent's label", () => {
  expect(otherLabels("urgent")).toEqual(["needs_check", "likely_false_alarm"]);
});

test("shownLabel uses the caregiver's label once decided", () => {
  expect(shownLabel({ ...base, verdict: "overridden", final_label: "needs_check" })).toBe("needs_check");
});

test("newUrgentIds only returns urgent pending incidents not seen before", () => {
  const old = [base];
  const now = [base, { ...base, id: 2 }, { ...base, id: 3, label: "needs_check" as const }];
  expect(newUrgentIds(old, now)).toEqual([2]);
});

test("timeAgo shows minutes", () => {
  expect(timeAgo(1000, 1000 * 1000 + 5 * 60 * 1000)).toBe("5 min ago");
});

test("verdictText describes a changed label", () => {
  expect(verdictText({ ...base, verdict: "overridden", final_label: "likely_false_alarm" }))
    .toBe("Changed from Urgent to Likely false alarm");
});
