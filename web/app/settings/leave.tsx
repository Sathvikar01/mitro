"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import { keepPath } from "@/components/keep-guest";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Refusal } from "@/components/ui/refusal";
import { send } from "@/lib/api";
import { briefingWords } from "@/lib/briefing-words";
import { supabase } from "@/lib/supabase";
import { useWords } from "@/lib/words";
import { SETTINGS, SHARED } from "@/lib/words/pages";

/** Only this device: the default of Supabase also ends the sessions of all the others. */
const signOut = () => supabase.auth.signOut({ scope: "local" });

/** A guest has no password to come back with, so the button asks first. */
export function SignOut({ guest }: { guest: boolean }) {
  const { t, lang } = useWords(SETTINGS);
  const { t: shared } = useWords(SHARED);
  const [asking, setAsking] = useState(false);
  return (
    <>
      <Button variant="outline" onClick={() => (guest ? setAsking(true) : void signOut())}>
        {t.signOut}
      </Button>
      <Dialog open={asking} onOpenChange={setAsking}>
        <DialogContent lang={lang}>
          <DialogHeader>
            <DialogTitle>{t.guestLeave}</DialogTitle>
            <DialogDescription>{t.guestLeaveHelp}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" className="text-brick" onClick={() => void signOut()}>
              {t.signOut}
            </Button>
            <Link href={keepPath("/settings")} className={buttonVariants()}>
              {shared.createAccount}
            </Link>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

const WORD = "DELETE";

/** All of it goes away and nothing brings it back, so one press is not enough. */
export function DeleteAccount() {
  const { t, lang } = useWords(SETTINGS);
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<unknown>(null);
  const sure = typed.trim() === WORD;

  async function leave(event: FormEvent) {
    event.preventDefault();
    if (!sure) return;
    setBusy(true);
    setProblem(null);
    try {
      await send("DELETE", "/me");
    } catch (error) {
      setProblem(error);
      setBusy(false);
      return;
    }
    await signOut().catch(() => undefined); // The account is gone, also when this fails.
    window.location.replace("/"); // A new page has nothing of the old account in its memory.
  }

  return (
    <>
      <Button
        variant="outline"
        className="text-brick"
        onClick={() => {
          setTyped("");
          setProblem(null);
          setOpen(true);
        }}
      >
        {t.deleteAccount}
      </Button>
      <Dialog open={open} onOpenChange={(next) => !busy && setOpen(next)}>
        <DialogContent lang={lang}>
          <form onSubmit={leave} className="contents">
            <DialogHeader>
              <DialogTitle>{t.deleteAsk}</DialogTitle>
              <DialogDescription>{t.deleteHelp}</DialogDescription>
            </DialogHeader>
            <div className="space-y-2">
              <Label htmlFor="sure">{t.typeDelete}</Label>
              <Input
                id="sure"
                value={typed}
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                onChange={(event) => setTyped(event.target.value)}
              />
              <Refusal error={problem} />
            </div>
            <DialogFooter>
              <DialogClose render={<Button type="button" variant="outline" disabled={busy} />}>
                {briefingWords(lang).cancel}
              </DialogClose>
              <Button type="submit" variant="destructive" disabled={!sure || busy}>
                {t.deleteAccount}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
