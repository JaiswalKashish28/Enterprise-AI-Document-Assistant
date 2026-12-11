import { createContext, useContext } from "react";
import type { AuthUser } from "../services/api";

export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "error";

interface AuthContextValue {
    user: AuthUser | null;
    status: AuthStatus;
    sessionError: string;
    sessionExpired: boolean;
    signIn: (email: string, password: string) => Promise<void>;
    signOut: () => void;
    retrySessionRestore: () => Promise<void>;
    continueSignedOut: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth() {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error("useAuth must be used within AuthProvider");
    }
    return context;
}
