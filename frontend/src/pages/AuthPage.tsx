import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useAuth } from "@/lib/auth";
import type { UserRole } from "@/lib/api";

interface AuthPageProps {
  mode: "login" | "register";
}

export function AuthPage({ mode }: AuthPageProps) {
  const isRegister = mode === "register";
  const { user, isLoading, login, register } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("candidate");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const navigationNotice = (location.state as { notice?: string } | null)?.notice;

  if (isLoading) return <p className="p-8 text-center text-muted-foreground">Loading your account...</p>;
  if (user) return <Navigate to={`/${user.role}`} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    setSubmitting(true);
    try {
      if (isRegister) {
        const hasSession = await register(email, password, role);
        if (hasSession) {
          navigate(`/${role}`, { replace: true });
        } else {
          setMessage("Account created. Check your email to confirm your address, then sign in.");
        }
      } else {
        await login(email, password);
        navigate("/dashboard", { replace: true });
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="fixed right-4 top-4">
        <ThemeToggle />
      </div>
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-2">
          <p className="text-sm font-semibold uppercase tracking-[0.18em] text-primary">
            Resume Match
          </p>
          <CardTitle>{isRegister ? "Create your account" : "Welcome back"}</CardTitle>
          <CardDescription>
            {isRegister
              ? "Choose how you will use the resume screening platform."
              : "Sign in to continue to your workspace."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" onSubmit={handleSubmit}>
            <label className="block space-y-2 text-sm font-medium">
              Email
              <Input
                autoComplete="email"
                required
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label className="block space-y-2 text-sm font-medium">
              Password
              <Input
                autoComplete={isRegister ? "new-password" : "current-password"}
                minLength={isRegister ? 8 : undefined}
                required
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              {isRegister && (
                <span className="block text-xs font-normal text-muted-foreground">
                  Use at least 8 characters.
                </span>
              )}
            </label>
            {isRegister && (
              <fieldset className="space-y-2">
                <legend className="text-sm font-medium">I am a</legend>
                <div className="grid grid-cols-2 gap-3">
                  {(["candidate", "recruiter"] as const).map((option) => (
                    <label
                      key={option}
                      className={`flex cursor-pointer items-center gap-2 rounded-md border p-3 text-sm capitalize ${
                        role === option ? "border-primary bg-primary/5" : "border-input"
                      }`}
                    >
                      <input
                        checked={role === option}
                        className="accent-primary"
                        name="role"
                        type="radio"
                        value={option}
                        onChange={() => setRole(option)}
                      />
                      {option}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {error && (
              <p className="rounded-md bg-destructive/10 p-3 text-sm text-destructive" role="alert">
                {error}
              </p>
            )}
            {message && (
              <p className="rounded-md bg-secondary p-3 text-sm" role="status">
                {message}
              </p>
            )}
            {navigationNotice && (
              <p className="rounded-md bg-secondary p-3 text-sm" role="status">
                {navigationNotice}
              </p>
            )}
            {!isRegister && (
              <div className="text-right text-sm">
                <Link
                  className="font-medium text-primary underline-offset-4 hover:underline"
                  to="/forgot-password"
                >
                  Forgot password?
                </Link>
              </div>
            )}
            <Button className="w-full" disabled={submitting} type="submit">
              {submitting ? "Please wait..." : isRegister ? "Create account" : "Sign in"}
            </Button>
          </form>
          <p className="mt-6 text-center text-sm text-muted-foreground">
            {isRegister ? "Already have an account?" : "New to Resume Match?"}{" "}
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
              to={isRegister ? "/login" : "/register"}
            >
              {isRegister ? "Sign in" : "Create an account"}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
