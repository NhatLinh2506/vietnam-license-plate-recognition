import { useEffect, useLayoutEffect, useState } from "react";
import AppLayout from "./components/AppLayout";
import ThemeToggle from "./components/ThemeToggle";
import CameraRecognition from "./CameraRecognition";
import Dashboard from "./Dashboard";
import History from "./History";
import ImageRecognition from "./ImageRecognition";
import Login from "./Login";
import Parking from "./Parking";
import Vehicles from "./Vehicles";
import VideoRecognition from "./VideoRecognition";
import { apiFetch, clearAuth, getRole, getToken, saveAuth } from "./api";
import { getCurrentPage, pageLabels } from "./navigation";

function Workspace({ account, onLogout, themeToggle }) {
  const [page, setPage] = useState(getCurrentPage);
  const [profile, setProfile] = useState(null);

  useEffect(() => {
    function syncPage() {
      setPage(getCurrentPage());
    }

    window.addEventListener("hashchange", syncPage);
    return () => window.removeEventListener("hashchange", syncPage);
  }, []);

  useEffect(() => {
    document.title = `${pageLabels[page]} | Plate AI`;
  }, [page]);

  useEffect(() => {
    const controller = new AbortController();

    async function loadProfile() {
      try {
        const response = await apiFetch("/api/auth/me", { signal: controller.signal });
        if (!response.ok) return;

        const user = await response.json();
        if (!controller.signal.aborted) setProfile(user);
      } catch {
        // The current login data stays available during a connection interruption.
      }
    }

    void loadProfile();
    return () => controller.abort();
  }, []);

  const currentAccount = profile ?? account;

  return (
    <AppLayout page={page} account={currentAccount} onLogout={onLogout} themeToggle={themeToggle}>
      <div className="shell-page" hidden={page !== "recognize"}>
        <ImageRecognition />
      </div>
      {page !== "recognize" && (
        <div className="shell-page" key={page}>
          {page === "dashboard" && <Dashboard />}
          {page === "camera" && <CameraRecognition />}
          {page === "parking" && <Parking />}
          {page === "video" && <VideoRecognition />}
          {page === "history" && <History />}
          {page === "vehicles" && <Vehicles isAdmin={currentAccount.role === "admin"} />}
        </div>
      )}
    </AppLayout>
  );
}

export default function App() {
  const [theme, setTheme] = useState(() => {
    try {
      const savedTheme = localStorage.getItem("plate-ai-theme");
      if (savedTheme === "light" || savedTheme === "dark") return savedTheme;
    } catch {
      // Private browsing can restrict access to storage.
    }
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  const [account, setAccount] = useState(() => {
    const token = getToken();
    return token ? { token, role: getRole(), username: "" } : null;
  });

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    function handleExpired() {
      setAccount(null);
    }

    window.addEventListener("auth-expired", handleExpired);
    return () => window.removeEventListener("auth-expired", handleExpired);
  }, []);

  useEffect(() => {
    if (!account) document.title = "Đăng nhập | Plate AI";
  }, [account]);

  function handleLogin(data) {
    saveAuth(data);
    window.history.replaceState(null, "", "#dashboard");
    setAccount({ token: data.access_token, role: data.role, username: data.username });
  }

  function handleLogout() {
    clearAuth();
    setAccount(null);
  }

  function toggleTheme() {
    const nextTheme = theme === "dark" ? "light" : "dark";
    setTheme(nextTheme);
    try {
      localStorage.setItem("plate-ai-theme", nextTheme);
    } catch {
      // The current tab can still change its appearance.
    }
  }

  const themeToggle = <ThemeToggle theme={theme} onToggle={toggleTheme} />;

  return account ? (
    <Workspace key={account.token} account={account} onLogout={handleLogout} themeToggle={themeToggle} />
  ) : (
    <Login onLogin={handleLogin} themeToggle={themeToggle} />
  );
}
