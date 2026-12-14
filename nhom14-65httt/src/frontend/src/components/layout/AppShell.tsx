import { useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import RouteErrorBoundary from "../common/RouteErrorBoundary";
import StorefrontShell from "../storefront/StorefrontShell";
import "./pages.css";

export default function AppShell() {
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  function search() {
    const q = query.trim();
    navigate(q ? `/search?${new URLSearchParams({ q })}` : "/search");
    setQuery("");
  }

  return (
    <StorefrontShell
      innerPage
      query={query}
      onQueryChange={setQuery}
      onSearchSubmit={search}
    >
      <RouteErrorBoundary>
        <Outlet />
      </RouteErrorBoundary>
    </StorefrontShell>
  );
}
