import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { getSupabaseAuthClient } from "@/lib/supabase";

export function ResetPasswordPage() {
  const navigate = useNavigate();
  const [checkingSession, setCheckingSession] = useState(true);
  const [hasRecoverySession, setHasRecoverySession] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    let unsubscribe = () => {};

    try {
      const supabase = getSupabaseAuthClient();
      const {
        data: { subscription },
      } = supabase.auth.onAuthStateChange((event, session) => {
        if (event === "PASSWORD_RECOVERY" && session && active) {
          setHasRecoverySession(true);
          setCheckingSession(false);
        }
      });
      unsubscribe = () => subscription.unsubscribe();

      void supabase.auth.getSession().then(({ data, error: sessionError }) => {
        if (!active) return;
        if (sessionError) {
          setError(sessionError.message);
        } else if (data.session) {
          setHasRecoverySession(true);
        }
        setCheckingSession(false);
      }).catch((sessionError: unknown) => {
        if (!active) return;
        setError(
          sessionError instanceof Error
            ? sessionError.message
            : "Could not verify the reset link.",
        );
        setCheckingSession(false);
      });
    } catch (sessionError) {
      setError(
        sessionError instanceof Error
          ? sessionError.message
          : "Could not verify the reset link.",
      );
      setCheckingSession(false);
    }

    return () => {
      active = false;
      unsubscribe();
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const { error: updateError } = await getSupabaseAuthClient().auth.updateUser({
        password,
      });
      if (updateError) throw updateError;
      navigate("/login", {
        replace: true,
        state: { notice: "Password updated. Sign in with your new password." },
      });
    } catch (updateError) {
      setError(
        updateError instanceof Error
          ? updateError.message
          : "Could not update your password.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-2">
          <CardTitle>Set a new password</CardTitle>
          <CardDescription>
            Choose a new password for your Resume Match account.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {checkingSession ? (
            <p className="text-sm text-muted-foreground" role="status">
              Verifying your reset link...
            </p>
          ) : !hasRecoverySession ? (
            <div className="space-y-4">
              <p className="text-sm text-destructive" role="alert">
                {error || "This reset link is invalid or has expired."}
              </p>
              <Link className="text-sm text-primary underline" to="/forgot-password">
                Request another reset link
              </Link>
            </div>
          ) : (
            <form className="space-y-5" onSubmit={submit}>
              <label className="block space-y-2 text-sm font-medium">
                New password
                <Input
                  autoComplete="new-password"
                  minLength={8}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </label>
              <label className="block space-y-2 text-sm font-medium">
                Confirm new password
                <Input
                  autoComplete="new-password"
                  minLength={8}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  required
                  type="password"
                  value={confirmPassword}
                />
              </label>
              {error && (
                <p className="text-sm text-destructive" role="alert">{error}</p>
              )}
              <Button className="w-full" disabled={submitting} type="submit">
                {submitting ? "Updating..." : "Update password"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
