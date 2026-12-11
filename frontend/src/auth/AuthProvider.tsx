import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import axios from "axios";
import {
    AUTH_SESSION_EXPIRED_EVENT,
    clearAccessToken,
    getAccessToken,
    getApiErrorMessage,
    getCurrentUser,
    loginUser,
    setAccessToken,
} from "../services/api";
import type { AuthUser } from "../services/api";
import { AuthContext } from "./authContext";
import type { AuthStatus } from "./authContext";

type SessionRestoreResult =
    | { type: "authenticated"; user: AuthUser }
    | { type: "unauthenticated"; sessionExpired?: boolean }
    | { type: "error"; message: string };

export function AuthProvider({ children }: { children: ReactNode }) {
    const [user, setUser] = useState<AuthUser | null>(null);
    const [status, setStatus] = useState<AuthStatus>(() =>
        getAccessToken() ? "loading" : "unauthenticated",
    );
    const [sessionError, setSessionError] = useState("");
    const [sessionExpired, setSessionExpired] = useState(false);

    const verifyStoredSession = useCallback(async (): Promise<SessionRestoreResult> => {
        if (!getAccessToken()) {
            return { type: "unauthenticated" };
        }

        try {
            return { type: "authenticated", user: await getCurrentUser() };
        } catch (error) {
            if (axios.isAxiosError(error) && error.response?.status === 401) {
                clearAccessToken();
                return { type: "unauthenticated", sessionExpired: true };
            }
            return {
                type: "error",
                message: getApiErrorMessage(error, "Unable to verify your session."),
            };
        }
    }, []);

    const applySessionResult = useCallback((result: SessionRestoreResult) => {
        if (result.type === "authenticated") {
            setUser(result.user);
            setSessionError("");
            setSessionExpired(false);
            setStatus("authenticated");
        } else if (result.type === "unauthenticated") {
            setUser(null);
            setSessionError("");
            setSessionExpired(Boolean(result.sessionExpired));
            setStatus("unauthenticated");
        } else {
            setSessionError(result.message);
            setStatus("error");
        }
    }, []);

    useEffect(() => {
        if (!getAccessToken()) {
            return;
        }
        let active = true;
        void verifyStoredSession().then((result) => {
            if (active) {
                applySessionResult(result);
            }
        });
        return () => {
            active = false;
        };
    }, [applySessionResult, verifyStoredSession]);

    const retrySessionRestore = useCallback(async () => {
        setStatus("loading");
        setSessionError("");
        applySessionResult(await verifyStoredSession());
    }, [applySessionResult, verifyStoredSession]);

    useEffect(() => {
        const handleExpiredSession = () => {
            setUser(null);
            setSessionError("");
            setSessionExpired(true);
            setStatus("unauthenticated");
        };
        window.addEventListener(AUTH_SESSION_EXPIRED_EVENT, handleExpiredSession);
        return () => window.removeEventListener(AUTH_SESSION_EXPIRED_EVENT, handleExpiredSession);
    }, []);

    const signIn = useCallback(async (email: string, password: string) => {
        setSessionError("");
        setSessionExpired(false);
        try {
            const response = await loginUser(email, password);
            if (!response.access_token || response.token_type.toLowerCase() !== "bearer") {
                throw new Error("The server returned an invalid login response.");
            }
            setAccessToken(response.access_token);
            setUser(await getCurrentUser());
            setSessionExpired(false);
            setStatus("authenticated");
        } catch (error) {
            clearAccessToken();
            setUser(null);
            setSessionExpired(false);
            setStatus("unauthenticated");
            throw error;
        }
    }, []);

    const signOut = useCallback(() => {
        clearAccessToken();
        setUser(null);
        setSessionError("");
        setSessionExpired(false);
        setStatus("unauthenticated");
    }, []);

    const value = useMemo(
        () => ({
            user,
            status,
            sessionError,
            sessionExpired,
            signIn,
            signOut,
            retrySessionRestore,
            continueSignedOut: signOut,
        }),
        [user, status, sessionError, sessionExpired, signIn, signOut, retrySessionRestore],
    );

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
