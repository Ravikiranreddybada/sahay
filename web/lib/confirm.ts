type Confirmable = { status: string; pending_action?: { type: string } | null };

type PendingConfirmation = { pending_action: { type: "confirm" } };

export function canConfirm(result: Confirmable): result is Confirmable & PendingConfirmation {
  return result.status === "needs_confirmation" && result.pending_action?.type === "confirm";
}
