import { useEffect, useState } from "react";
import { Button, Chip, Input } from "./ui";

export type VaultLifecycleState = {
  archived: boolean;
  review_on: string;
  review_due: boolean;
  review_timezone: string;
  count: number;
  events_limit: number;
  state_hash: string;
};

export type VaultLifecycleAction = "archive" | "restore" | "review";

export function VaultRetentionControls({
  label,
  lifecycle,
  disabled,
  onAction,
}: {
  label: string;
  lifecycle?: VaultLifecycleState;
  disabled: boolean;
  onAction: (action: VaultLifecycleAction, reviewOn: string) => void;
}) {
  const [reviewOn, setReviewOn] = useState(lifecycle?.review_on || "");
  useEffect(() => {
    setReviewOn(lifecycle?.review_on || "");
  }, [lifecycle?.state_hash, lifecycle?.review_on]);

  if (!lifecycle) {
    return (
      <p className="text-xs text-text-3 mt-2">
        Archive/review controls unavailable. Refresh entries or update the backend.
      </p>
    );
  }

  const reserved = lifecycle.count >= lifecycle.events_limit - 1;

  return (
    <div className="mt-3 space-y-2.5 border-t border-line pt-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone={lifecycle.archived ? "neutral" : lifecycle.review_due ? "warning" : "success"}>
          {lifecycle.archived ? "Archived · values and content history blocked" : "Active"}
          {lifecycle.review_due ? " · Review due" : ""}
        </Chip>
      </div>

      <div className="max-w-xs">
        <Input
          label={`Review date for ${label}`}
          aria-label={`Review date for ${label}`}
          type="date"
          value={reviewOn}
          disabled={disabled || reserved}
          onChange={(event) => setReviewOn(event.target.value)}
        />
      </div>

      <p className="text-xs text-text-3 leading-relaxed">
        Review dates use {lifecycle.review_timezone}. Encrypted data is retained; dates never delete
        or reveal it. Archive/review changes used: {lifecycle.count}/{lifecycle.events_limit}; the
        last slot is reserved for restoration.
      </p>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={disabled || reserved || reviewOn === lifecycle.review_on}
          onClick={() => onAction("review", reviewOn)}
        >
          Preview review date change
        </Button>
        {lifecycle.archived ? (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={disabled}
            onClick={() => onAction("restore", "")}
          >
            Preview restore archived entry · T2
          </Button>
        ) : (
          <Button
            type="button"
            variant="danger"
            size="sm"
            disabled={disabled || reserved}
            onClick={() => onAction("archive", reviewOn)}
          >
            Preview archive entry · T4
          </Button>
        )}
      </div>
    </div>
  );
}
