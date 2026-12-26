import { useEffect, useRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
}

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
}: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      aria-describedby={description ? "ai-dialog-description" : undefined}
      aria-labelledby="ai-dialog-title"
      className="fixed left-1/2 top-1/2 m-0 max-h-[85vh] w-[calc(100%-2rem)] max-w-3xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border bg-background p-0 text-foreground shadow-xl backdrop:bg-black/50"
      onClick={(event) => {
        if (event.target === event.currentTarget) dialogRef.current?.close();
      }}
      onClose={() => onOpenChange(false)}
    >
      <div className="flex items-start justify-between gap-4 border-b p-6">
        <div>
          <h2 className="text-xl font-semibold" id="ai-dialog-title">{title}</h2>
          {description && (
            <p className="mt-1 text-sm text-muted-foreground" id="ai-dialog-description">
              {description}
            </p>
          )}
        </div>
        <Button
          aria-label="Close dialog"
          onClick={() => dialogRef.current?.close()}
          size="sm"
          type="button"
          variant="ghost"
        >
          Close
        </Button>
      </div>
      <div className="p-6">{children}</div>
    </dialog>
  );
}
