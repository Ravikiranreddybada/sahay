import { createAuthClient } from "@neon/auth/next";
import { logInWithNeon, type Account } from "@/lib/account";

/**
 * "Continue with Google" for demo accounts, through Neon Auth (proxied at /api/auth). Neon Auth only
 * proves who the person is: its token is exchanged for a Sahay session and its own session is ended.
 */

export const googleEnabled = process.env.NEXT_PUBLIC_NEON_AUTH === "true";

const RETURN = "google";
const FAILED = "Google sign-in did not work. Please try again.";

export async function startGoogle() {
  const { error } = await createAuthClient().signIn.social({
    provider: "google",
    callbackURL: `${window.location.origin}/login?${RETURN}=1`,
  });
  if (error) throw new Error(FAILED);
}

export const isGoogleReturn = () => googleEnabled && new URLSearchParams(window.location.search).has(RETURN);

export async function finishGoogle(): Promise<Account> {
  const client = createAuthClient();
  const { data } = await client.getSession(); // also redeems the one-time verifier in the URL
  window.history.replaceState(null, "", window.location.pathname);
  const token = data?.session.token;
  if (!token) throw new Error(FAILED);
  try {
    return await logInWithNeon(token);
  } finally {
    await client.signOut().catch(() => {});
  }
}
