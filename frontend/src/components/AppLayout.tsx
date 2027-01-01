import { Link, Outlet, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ThemeToggle";
import { useAuth } from "@/lib/auth";

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed.";
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      navigate("/login", {
        replace: true,
        state: {
          notice: `Your local session was cleared, but Supabase sign-out failed: ${describeError(error)}`,
        },
      });
    }
  }

  return (
    <>
      <nav className="sticky top-0 z-50 flex w-full items-center justify-between gap-2 border-b bg-background/95 px-4 py-3 backdrop-blur">
        <div className="flex min-w-0 items-center gap-3">
          <Link
            className="shrink-0 text-sm font-semibold text-primary"
            to={user ? `/${user.role}` : "/"}
          >
            Resume Match
          </Link>
          <span
            className="hidden max-w-[120px] truncate text-sm text-muted-foreground sm:inline"
            title={user?.email ?? ""}
          >
            {user?.email}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {user?.role === "candidate" && (
            <Link
              className="inline-flex h-9 items-center rounded-md px-2 text-sm font-medium text-primary hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-3"
              to="/interview"
            >
              Interview
            </Link>
          )}
          <ThemeToggle />
          <Button
            className="h-9 px-3"
            onClick={() => void handleLogout()}
            type="button"
            variant="outline"
          >
            Sign out
          </Button>
        </div>
      </nav>
      <main className="mx-auto w-full max-w-7xl space-y-6 px-4 py-5 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </>
  );
}
