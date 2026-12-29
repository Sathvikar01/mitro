/**
 * The account with sample data that anyone can open. backend/scripts/demo_history.py makes it.
 * An empty value in the environment takes the demo away from the sign-in page.
 */
export const DEMO = {
  email: process.env.NEXT_PUBLIC_DEMO_EMAIL ?? "reader@example.test",
  password: process.env.NEXT_PUBLIC_DEMO_PASSWORD ?? "long-enough",
};
