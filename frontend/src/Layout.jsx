import { NavLink, Outlet } from "react-router-dom";
import { useEffect, useState } from "react";
import { api } from "./api.js";

export default function Layout() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api
      .health()
      .then((h) => !cancelled && setHealth(h))
      .catch(() => !cancelled && setHealth({ status: "unreachable" }));
    const interval = setInterval(() => {
      api
        .health()
        .then((h) => !cancelled && setHealth(h))
        .catch(() => !cancelled && setHealth({ status: "unreachable" }));
    }, 15000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const automationOn = health?.automation_enabled;
  const reachable = health?.status === "ok";

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="wordmark">
          healer<span>.</span>console
        </div>
        <nav>
          <NavLink to="/" end className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            Incidents
          </NavLink>
          <NavLink to="/metrics" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            Metrics
          </NavLink>
        </nav>
        <div className="automation-pill">
          <div>
            <span
              className="dot"
              style={{ background: reachable ? "var(--accent-green)" : "var(--accent-red)" }}
            />
            API {reachable ? "online" : "unreachable"}
          </div>
          <div style={{ marginTop: 6 }}>
            <span
              className="dot"
              style={{ background: automationOn ? "var(--accent-amber)" : "var(--accent-gray)" }}
            />
            Automation {automationOn ? "enabled" : "disabled"}
          </div>
        </div>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
