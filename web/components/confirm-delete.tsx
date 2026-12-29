"use client";

import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

/** Nothing that the reader wrote goes away with one press. */
export function ConfirmDelete({
  open,
  title,
  children,
  keep,
  action,
  lang,
  onClose,
  onDelete,
}: {
  open: boolean;
  title: string;
  /** What goes away with it. */
  children: ReactNode;
  keep: string;
  action: string;
  lang?: string;
  onClose: () => void;
  onDelete: () => void;
}) {
  // The words stay while the dialog fades out, also when the page has let go of the thing.
  const [shown, setShown] = useState({ title, children });
  if (open && (shown.title !== title || shown.children !== children)) {
    setShown({ title, children });
  }
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent lang={lang}>
        <DialogHeader>
          <DialogTitle>{shown.title}</DialogTitle>
          <DialogDescription>{shown.children}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <DialogClose render={<Button variant="outline" />}>{keep}</DialogClose>
          <Button variant="destructive" onClick={onDelete}>
            {action}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
