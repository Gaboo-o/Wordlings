import type { FormEvent } from "react";
import css from "./Notebook.module.css";

type Props = {
  signup: boolean;
  target: string;
  busy: boolean;
  signIn: (e: FormEvent<HTMLFormElement>) => void;
  switchMode: () => void;
};

export function AccountForm({ signup, target, busy, signIn, switchMode }: Props) {
  return (
    <>
      <p>
        {target
          ? "Keep your story with this meaning. Only you can see it in Wordlings."
          : "Keep your family stories in a private notebook."}
        {signup && " In a public demo, use an alias and fictional stories. There’s no password reset."}
      </p>
      <form className={css.form} key={signup ? "signup" : "login"} onSubmit={signIn}>
        <label>
          Username
          <input
            name="username"
            autoComplete="username"
            spellCheck={false}
            autoCapitalize="none"
            required
            pattern="[A-Za-z0-9_]{3,32}"
            maxLength={32}
            title="3–32 letters, numbers or underscores"
          />
        </label>
        {signup && <small>Use 3–32 letters (A–Z), numbers or underscores.</small>}
        <label>
          Passphrase
          <input
            name="password"
            type="password"
            autoComplete={signup ? "new-password" : "current-password"}
            required
            minLength={signup ? 15 : 1}
            maxLength={128}
          />
        </label>
        {signup && <small>Choose a unique passphrase of at least 15 characters.</small>}
        <div className={css.actions}>
          <button disabled={busy} className="dark">
            {busy ? "Please wait…" : signup ? "Create account" : "Sign in"}
          </button>
          <button type="button" disabled={busy} className={css.link} onClick={() => switchMode()}>
            {signup ? "Sign in instead" : "Create account"}
          </button>
        </div>
      </form>
    </>
  );
}
