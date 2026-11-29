import { useState } from "react";
import { ArrowRight, CarFront, Eye, EyeOff, LoaderCircle, LockKeyhole, ScanLine, UserRound } from "lucide-react";
import { apiFetch, errorMessage, readJson } from "./api";
import { Feedback } from "./components/ui";
import "./Login.css";

export default function Login({ onLogin, themeToggle }) {
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    if (loading) return;

    const fields = new FormData(event.currentTarget);
    setLoading(true);
    setError("");

    try {
      const response = await apiFetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          username: fields.get("username"),
          password: fields.get("password"),
        }),
      });

      onLogin(await readJson(response, "Không thể đăng nhập. Vui lòng thử lại."));
    } catch (err) {
      setError(errorMessage(err, "Đăng nhập thất bại."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-overview" aria-labelledby="login-overview-title">
        <div className="login-brand">
          <span className="login-brand-icon"><ScanLine size={24} aria-hidden="true" /></span>
          <span><strong>Plate AI</strong><small>Quản lý bãi xe</small></span>
        </div>
        <div className="login-overview-content">
          <div className="login-visual" aria-hidden="true">
            <div className="login-scan-frame"><CarFront size={110} strokeWidth={1.3} /></div>
          </div>
          <h2 id="login-overview-title">Vận hành bãi xe thông minh</h2>
          <p>Giám sát cổng ra vào, nhận diện biển số và tra cứu phương tiện trong một hệ thống.</p>
        </div>
      </section>

      <section className="login-access" aria-labelledby="login-title">
        <div className="login-card">
          <header>
            <h1 id="login-title">Đăng nhập</h1>
            <p>Sử dụng tài khoản được cấp để truy cập hệ thống.</p>
          </header>

          <form className="login-form" onSubmit={handleSubmit} aria-busy={loading}>
            <label className="ui-field" htmlFor="login-username">Tên đăng nhập</label>
            <div className="login-field">
              <UserRound size={18} aria-hidden="true" />
              <input id="login-username" name="username" autoComplete="username" required disabled={loading} placeholder="Nhập tên đăng nhập" />
            </div>

            <label className="ui-field" htmlFor="login-password">Mật khẩu</label>
            <div className="login-field">
              <LockKeyhole size={18} aria-hidden="true" />
              <input id="login-password" type={showPassword ? "text" : "password"} name="password" autoComplete="current-password" required disabled={loading} placeholder="Nhập mật khẩu" />
              <button type="button" className="login-password-toggle" onClick={() => setShowPassword(!showPassword)} aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}>
                {showPassword ? <EyeOff size={19} aria-hidden="true" /> : <Eye size={19} aria-hidden="true" />}
              </button>
            </div>

            <Feedback>{error}</Feedback>
            <button type="submit" className="ui-button ui-button-primary login-submit" disabled={loading}>
              {loading ? <><LoaderCircle size={18} className="ui-spin" aria-hidden="true" /> Đang đăng nhập</> : <>Đăng nhập <ArrowRight size={18} aria-hidden="true" /></>}
            </button>
          </form>
          <div className="login-preferences">{themeToggle}</div>
        </div>
      </section>
    </main>
  );
}
