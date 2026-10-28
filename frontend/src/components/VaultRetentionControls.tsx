import { useEffect, useState } from "react";

export type VaultLifecycleState = { archived: boolean; review_on: string; review_due: boolean; review_timezone: string; count: number; events_limit: number; state_hash: string };
export type VaultLifecycleAction = "archive" | "restore" | "review";

export function VaultRetentionControls({ label, lifecycle, disabled, onAction }: {
  label: string; lifecycle?: VaultLifecycleState; disabled: boolean;
  onAction: (action: VaultLifecycleAction, reviewOn: string) => void;
}) {
  const [reviewOn, setReviewOn] = useState(lifecycle?.review_on || "");
  useEffect(() => { setReviewOn(lifecycle?.review_on || ""); }, [lifecycle?.state_hash, lifecycle?.review_on]);
  if (!lifecycle) return <p>Archive/review controls unavailable. Refresh entries or update the backend.</p>;
  const reserved = lifecycle.count >= lifecycle.events_limit - 1;
  return <div className="mt-3 space-y-2 border-t border-white/20 pt-2">
    <p>{lifecycle.archived ? "Archived · values and content history blocked" : "Active"}{lifecycle.review_due ? " · Review due" : ""}</p>
    <label>Review date for {label}<input aria-label={`Review date for ${label}`} type="date" value={reviewOn} disabled={disabled || reserved}
      onChange={event => setReviewOn(event.target.value)} className="block bg-black border p-2" /></label>
    <p className="text-xs">Review dates use {lifecycle.review_timezone}. Encrypted data is retained; dates never delete or reveal it. Archive/review changes used: {lifecycle.count}/{lifecycle.events_limit}; the last slot is reserved for restoration.</p>
    <div className="flex flex-wrap gap-2">
      <button disabled={disabled || reserved || reviewOn === lifecycle.review_on} onClick={() => onAction("review", reviewOn)}>Preview review date change</button>
      {lifecycle.archived ? <button disabled={disabled} onClick={() => onAction("restore", "")}>Preview restore archived entry · T2</button>
        : <button disabled={disabled || reserved} onClick={() => onAction("archive", reviewOn)}>Preview archive entry · T4</button>}
    </div>
  </div>;
}
