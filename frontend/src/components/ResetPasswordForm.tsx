"use client";

import { useActionState, useSyncExternalStore } from "react";
import { completePasswordReset } from "@/app/actions";
import { PasswordField } from "./PasswordField";

function subscribeToHashChange(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function resetTokenFromHash() {
  return new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
}

export function ResetPasswordForm({
  copy,
  showPassword,
  hidePassword,
}: {
  copy: {
    passwordLabel: string;
    confirmLabel: string;
    submit: string;
    loading: string;
    missingToken: string;
    success: string;
    invalid: string;
    mismatch: string;
    error: string;
  };
  showPassword: string;
  hidePassword: string;
}) {
  const [state, action, pending] = useActionState(completePasswordReset, null);
  const token = useSyncExternalStore(subscribeToHashChange, resetTokenFromHash, () => null);

  if (token === null) return <p role="status">{copy.loading}</p>;
  if (!token) return <p className="form-error" role="alert">{copy.missingToken}</p>;

  return (
    <>
      {state ? (
        <p className={state.status === "success" ? "form-success" : "form-error"} role="status">
          {copy[state.status]}
        </p>
      ) : null}
      {state?.status === "success" ? null : (
        <form action={action}>
          <input type="hidden" name="token" value={token} />
          <PasswordField
            label={copy.passwordLabel}
            ariaLabel={copy.passwordLabel}
            name="password"
            autoComplete="new-password"
            defaultValue=""
            minLength={12}
            required
            showLabel={showPassword}
            hideLabel={hidePassword}
          />
          <PasswordField
            label={copy.confirmLabel}
            ariaLabel={copy.confirmLabel}
            name="confirmPassword"
            autoComplete="new-password"
            defaultValue=""
            minLength={12}
            required
            showLabel={showPassword}
            hideLabel={hidePassword}
          />
          <button className="primary-button" type="submit" disabled={pending}>
            {copy.submit}
          </button>
        </form>
      )}
    </>
  );
}
