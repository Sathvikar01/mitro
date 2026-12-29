import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { PageHead } from "@/components/page-head";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

export const metadata: Metadata = {
  title: "Privacy",
  description: "What Mitro keeps about you, who can see it, and how you delete it.",
};

/** The facts of docs/privacy.md in plain words. Change both together. */
export default function PrivacyPage() {
  return (
    <Page>
      <PageHead title="Privacy">
        What Mitro keeps about you, who can see it, and how you delete it.
      </PageHead>
      <div className={COLUMN}>
        <div className="max-w-[65ch] space-y-12 pt-10 md:space-y-14 md:pt-14">
          <Part title="What Mitro keeps">
            <List>
              <li>Your place in each book, your highlights, notes, thoughts and questions.</li>
              <li>The answers and briefings that Mitro wrote for you.</li>
              <li>
                Short sentences about your reading, made from your own words. Your journal shows
                each one, with the words it comes from.
              </li>
              <li>The books that you add, and your settings.</li>
              <li>
                For each call to the AI: the time, the size and the cost, without any text of yours.
              </li>
            </List>
          </Part>

          <Part title="What Mitro does not keep">
            <p>
              Mitro does not store recordings of your voice. It keeps the written text of a question
              that you speak.
            </p>
            <p>
              It must not note your level of knowledge, personality, habits, health, faith,
              politics, caste or sexuality. A check stops such sentences, but it does not find all
              of them. If you see one in your journal, delete it.
            </p>
          </Part>

          <Part title="Who can see it">
            <p>
              Your history, your journal and the books you add belong to your account. Other readers
              cannot open them. The team can use a history only when its reader agrees in Settings.
            </p>
          </Part>

          <Part title="What goes to Sarvam AI">
            <p>Sarvam AI writes, translates and speaks for Mitro. For this it receives:</p>
            <List>
              <li>your questions, the text you select, and your recordings;</li>
              <li>the parts of the book that belong to your question or your briefing;</li>
              <li>
                your wishes for the answers, and the notes and words of yours that are close to the
                question;
              </li>
              <li>after a reading session, your own words from it, to write your journal.</li>
            </List>
          </Part>

          <Part title="When you read without an account">
            <p>
              Mitro makes a private guest account for your browser. If you sign out or clear the
              browser, you cannot open it again. Mitro deletes it after 30 days without use. When
              you add an email and a password, everything stays.
            </p>
          </Part>

          <Part title="Messages in Telegram">
            <p>
              Messages are off until you turn them on in Settings and confirm it in the chat.
              Telegram then sees the messages and the voice notes, and a message can hold words that
              you marked or wrote. Send /stop in the chat, or use Settings, to end them.
            </p>
          </Part>

          <Part title="How you delete it">
            <List>
              <li>
                <strong className="font-medium">One memory:</strong> open your{" "}
                <Link href="/memory" className="link">
                  journal
                </Link>{" "}
                and choose Delete. Your own words stay in History until you delete them there.
              </li>
              <li>
                <strong className="font-medium">One note or question:</strong> delete it in{" "}
                <Link href="/history" className="link">
                  History
                </Link>
                . Each memory that depends on it goes too.
              </li>
              <li>
                <strong className="font-medium">The whole history, or your account:</strong> use{" "}
                <Link href="/settings" className="link">
                  Settings
                </Link>
                . With the account, everything above is deleted.
              </li>
            </List>
            <p>A copy that you saved to your own device stays there.</p>
          </Part>
        </div>
      </div>
    </Page>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4 text-pretty">
      <h2 className="display text-title">{title}</h2>
      {children}
    </section>
  );
}

const List = ({ children }: { children: ReactNode }) => (
  <ul className="marker:text-aqua-line list-disc space-y-2 pl-5">{children}</ul>
);
