import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { getApiErrorMessage, resetPassword } from "../services/api";
import { isValidPassword, PASSWORD_REQUIREMENT } from "../services/authValidation";

export default function ResetPassword() {
    const [searchParams] = useSearchParams();
    const navigate = useNavigate();
    const token = searchParams.get("token") ?? "";
    const [password, setPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");
    const [error, setError] = useState("");
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setError("");
        if (!token) {
            setError("This reset link is invalid or incomplete. Request a new one.");
            return;
        }
        if (!isValidPassword(password)) {
            setError(PASSWORD_REQUIREMENT);
            return;
        }
        if (password !== confirmPassword) {
            setError("The passwords do not match.");
            return;
        }

        setSubmitting(true);
        try {
            const response = await resetPassword(token, password);
            navigate("/login", { replace: true, state: { message: response.message } });
        } catch (resetError) {
            setError(getApiErrorMessage(resetError, "Unable to reset your password. The link may have expired."));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <AuthLayout title="Choose a new password" description="Set a new password for your DocuMind account.">
            {error && <p className="auth-feedback auth-error" role="alert">{error}</p>}
            {!token ? (
                <p className="auth-feedback auth-error" role="alert">
                    This reset link is invalid or incomplete. <Link to="/forgot-password">Request a new link</Link>.
                </p>
            ) : (
                <form className="auth-form" onSubmit={handleSubmit}>
                    <label className="auth-field" htmlFor="reset-password">
                        New password
                        <input
                            id="reset-password"
                            type="password"
                            autoComplete="new-password"
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            minLength={12}
                            maxLength={128}
                            required
                        />
                        <small>{PASSWORD_REQUIREMENT}</small>
                    </label>
                    <label className="auth-field" htmlFor="confirm-password">
                        Confirm new password
                        <input
                            id="confirm-password"
                            type="password"
                            autoComplete="new-password"
                            value={confirmPassword}
                            onChange={(event) => setConfirmPassword(event.target.value)}
                            minLength={12}
                            maxLength={128}
                            required
                        />
                    </label>
                    <button className="primary-button auth-submit" type="submit" disabled={submitting}>
                        {submitting ? "Updating password..." : "Update password"}
                    </button>
                </form>
            )}
            <div className="auth-links">
                <Link to="/login">Back to sign in</Link>
            </div>
        </AuthLayout>
    );
}
