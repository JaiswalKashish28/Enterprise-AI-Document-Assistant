import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { getApiErrorMessage, requestPasswordReset } from "../services/api";

export default function ForgotPassword() {
    const [email, setEmail] = useState("");
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setError("");
        setMessage("");
        setSubmitting(true);
        try {
            const response = await requestPasswordReset(email.trim());
            setMessage(response.message);
        } catch (requestError) {
            setError(getApiErrorMessage(requestError, "Unable to submit your request. Please try again."));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <AuthLayout title="Reset your password" description="Enter your account email and we'll send reset instructions if the account exists.">
            {message && <p className="auth-feedback auth-success" role="status">{message}</p>}
            {error && <p className="auth-feedback auth-error" role="alert">{error}</p>}
            <form className="auth-form" onSubmit={handleSubmit}>
                <label className="auth-field" htmlFor="forgot-email">
                    Email address
                    <input
                        id="forgot-email"
                        type="email"
                        autoComplete="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        maxLength={254}
                        required
                    />
                </label>
                <button className="primary-button auth-submit" type="submit" disabled={submitting}>
                    {submitting ? "Submitting..." : "Send reset instructions"}
                </button>
            </form>
            <div className="auth-links">
                <Link to="/login">Back to sign in</Link>
            </div>
        </AuthLayout>
    );
}
