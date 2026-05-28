import { NavLink } from "react-router-dom";

import { ScopeBar } from "./ScopeBar";

const navItems = [
  ["/", "Overview"],
  ["/run", "Agent Run"],
  ["/catalog", "Catalog"],
  ["/capsules", "Tool Capsules"],
  ["/artifacts", "Artifacts"],
  ["/approvals", "Approvals"],
  ["/audit", "Activity / Audit"],
  ["/billing", "Billing"],
  ["/policies", "Policies"],
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="app-shell">
      <aside className="side-nav" aria-label="Primary navigation">
        <div className="brand-mark">
          <span className="brand-mark__sigil">SM</span>
          <div>
            <strong>Smart MCP</strong>
            <small>Cloud Control Plane</small>
          </div>
        </div>
        <nav>
          {navItems.map(([to, label]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "nav-link nav-link--active" : "nav-link")} end={to === "/"}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="side-nav__footer">
          <span>Plan-only MVP</span>
          <small>No direct apply exposed</small>
        </div>
      </aside>
      <div className="workspace-frame">
        <ScopeBar />
        <main className="main-content">{children}</main>
      </div>
    </div>
  );
}
