import type { ReactNode } from "react";
import { BrainCircuit } from "lucide-react";
import { Link } from "react-router-dom";

interface AuthLayoutProps {
    title: string;
    description: string;
    children: ReactNode;
}

export default function AuthLayout({ title, description, children }: AuthLayoutProps) {
    return (
        <main className="auth-page">
            <section className="auth-card">
                <Link className="auth-brand" to="/login" aria-label="DocuMind sign in">
                    <span className="auth-brand-icon"><BrainCircuit size={23} /></span>
                    <span>
                        <strong>DocuMind</strong>
                        <small>AI DOCUMENT INTELLIGENCE</small>
                    </span>
                </Link>
                <header className="auth-heading">
                    <h1>{title}</h1>
                    <p>{description}</p>
                </header>
                {children}
            </section>
        </main>
    );
}
