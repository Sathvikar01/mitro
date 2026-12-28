/**
 * The idempotency key of an action. The same action again keeps its key, so a second try after a
 * lost answer counts once. The server refuses a used key with other content, so a change of the
 * content gives a new key.
 */
export class RetryKey {
  private last: { content: string; key: string } | null = null;

  for(content: unknown): string {
    const text = JSON.stringify(content);
    if (this.last?.content !== text) this.last = { content: text, key: crypto.randomUUID() };
    return this.last.key;
  }

  /** The action is saved. The next one is a new action, also with the same words. */
  done() {
    this.last = null;
  }
}
