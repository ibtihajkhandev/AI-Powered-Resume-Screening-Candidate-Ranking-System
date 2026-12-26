import { Navigate } from "react-router-dom";

import { useAuth } from "@/lib/auth";

export function RoleRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <p className="p-8 text-center text-muted-foreground">Loading your account...</p>;
  return <Navigate to={user ? `/${user.role}` : "/login"} replace />;
}
