import { useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import {
  getBackendStatus,
  retryPendingBackendRequests,
  subscribeBackendStatus,
} from "@/lib/api";

export function BackendStatusBanner() {
  const status = useSyncExternalStore(
    subscribeBackendStatus,
    getBackendStatus,
    getBackendStatus,
  );

  if (!status.isRetrying && !status.needsManualRetry) return null;

  return (
    <div
      aria-live="polite"
      className="sticky top-0 z-50 flex flex-wrap items-center justify-center gap-3 border-b border-amber-300 bg-amber-50 px-4 py-2 text-center text-sm text-amber-950 dark:border-amber-900 dark:bg-amber-950/90 dark:text-amber-100"
      role="status"
    >
      <span>
        Backend is waking up, this may take up to a minute on free hosting...
      </span>
      {status.needsManualRetry && (
        <Button
          disabled={status.isRetrying}
          onClick={() => void retryPendingBackendRequests()}
          size="sm"
          type="button"
          variant="outline"
        >
          Retry
        </Button>
      )}
    </div>
  );
}
