import { useRef } from "react";
import { notify, type Notice } from "@/components/ui/notice";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ConfigForm } from "../onboarding/ConfigForm";

interface SettingsModalProps {
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
}

export function SettingsModal({ isOpen, onOpenChange }: SettingsModalProps) {
  // Who had the focus when the dialog opened, to give it back. There is no Dialog.Trigger:
  // the dialog is opened from the header, the empty states and the sidebar.
  const opener = useRef<HTMLElement | null>(null);
  // A message for after the dialog is gone: announced once the focus is back on a visible element.
  const pending = useRef<Notice | null>(null);

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogContent 
        className="sm:max-w-md" 
        onOpenAutoFocus={() => {
          const active = document.activeElement;
          opener.current = active instanceof HTMLElement ? active : null;
        }}
        onCloseAutoFocus={(e) => {
          // Radix would return the focus to a trigger, which does not exist: it would fall on <body>.
          e.preventDefault();
          const back = opener.current;
          if (back?.isConnected) back.focus();
          const notice = pending.current;
          opener.current = null;
          pending.current = null;
          if (notice) notify(notice);
        }}
        onInteractOutside={(e) => {
          // Prevent closing by clicking outside if it's a "force" configuration
          // For now, we'll allow it if the user wants, but the request was to make it 
          // closable only via buttons.
          e.preventDefault();
        }}
      >
        <DialogHeader>
          <DialogTitle>Recalculate Health Stats</DialogTitle>
          <DialogDescription>
            Update your profile metrics to regenerate the health dashboard.
          </DialogDescription>
        </DialogHeader>
        <div className="py-4">
          <ConfigForm 
            onSuccess={(notice) => {
              pending.current = notice ?? null;
              onOpenChange(false);
            }} 
            submitLabel="Update & Recalculate" 
          />
        </div>
      </DialogContent>
    </Dialog>
  );
}
