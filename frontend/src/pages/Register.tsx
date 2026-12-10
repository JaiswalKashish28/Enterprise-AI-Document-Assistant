import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import { getApiErrorMessage, registerUser } from "../services/api";
import { isValidPassword, PASSWORD_REQUIREMENT } from "../services/authValidation";

export default function Register() {
    const navigate = useNavigate();
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setError("");
        if (!isValidPassword(password)) {
            setError(PASSWORD_REQUIREMENT);
            return;
        }

        setSubmitting(true);
        try {
            const response = await registerUser(email.trim(), password);
            navigate("/login", { replace: true, state: { message: response.message } });
        } catch (registrationError) {
            setError(getApiErrorMessage(registrationError, "Unable to create your account. Please try again."));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <AuthLayout title="Create your account" description="Register to start using your DocuMind workspace.">
            {error && <p className="auth-feedback auth-error" role="alert">{error}</p>}
            <form className="auth-form" onSubmit={handleSubmit}>
                <label className="auth-field" htmlFor="register-email">
                    Email address
                    <input
                        id="register-email"
                        type="email"
                        autoComplete="email"
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        maxLength={254}
                        required
                    />
                </label>
                <label className="auth-field" htmlFor="register-password">
                    Password
                    <input
                        id="register-password"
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
                <button className="primary-button auth-submit" type="submit" disabled={submitting}>
                    {submitting ? "Creating account..." : "Create account"}
                </button>
            </form>
            <div className="auth-links">
                <span>Already registered? <Link to="/login">Sign in</Link></span>
            </div>
        </AuthLayout>
    );
}
