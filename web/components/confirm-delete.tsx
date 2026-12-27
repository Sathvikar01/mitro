"use client";

import type { ReactNode } from "react";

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
  onClose,
  onDelete,
}: {
  open: boolean;
  title: string;
  /** What goes away with it. */
  children: ReactNode;
  keep: string;
  action: string;
  onClose: () => void;
  onDelete: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{children}</DialogDescription>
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
