import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/authContext";
import AuthLayout from "../components/AuthLayout";
import { getLoginErrorMessage } from "../services/api";

interface LoginLocationState {
    from?: string;
    message?: string;
    sessionExpired?: boolean;
}

export default function Login() {
    const { signIn } = useAuth();
    const location = useLocation();
    const navigate = useNavigate();
    const locationState = location.state as LoginLocationState | null;
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [sessionExpired, setSessionExpired] = useState(Boolean(locationState?.sessionExpired));
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setError("");
        setSessionExpired(false);
        setSubmitting(true);
        try {
            await signIn(email.trim(), password);
            navigate(locationState?.from || "/", { replace: true });
        } catch (loginError) {
            setError(getLoginErrorMessage(loginError));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <AuthLayout title="Welcome back" description="Sign in to continue to your workspace.">
            {locationState?.message && <p className="auth-feedback auth-success" role="status">{locationState.message}</p>}
            {(error || sessionExpired) && (
                <p className="auth-feedback auth-error" role="alert">
                    {error || "Your session expired. Please sign in again."}
                </p>
            )}
            <form className="auth-form" onSubmit={handleSubmit}>
                <label className="auth-field" htmlFor="login-email">
                    Email address
                    <input
                        id="login-email"
                        type="email"
                        autoComplete="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        maxLength={254}
                        required
                    />
                </label>
                <label className="auth-field" htmlFor="login-password">
                    Password
                    <input
                        id="login-password"
                        type="password"
                        autoComplete="current-password"
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        maxLength={128}
                        required
                    />
                </label>
                <button className="primary-button auth-submit" type="submit" disabled={submitting}>
                    {submitting ? "Signing in..." : "Sign in"}
                </button>
            </form>
            <div className="auth-links">
                <Link to="/forgot-password">Forgot your password?</Link>
                <span>New to DocuMind? <Link to="/register">Create an account</Link></span>
            </div>
        </AuthLayout>
    );
}
