import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth/authContext";

export default function ProtectedRoute() {
    const { user, status, sessionExpired } = useAuth();
    const location = useLocation();

    if (status === "loading") {
        return <main className="auth-state">Restoring your session...</main>;
    }
    if (!user) {
        return (
            <Navigate
                to="/login"
                replace
                state={{ from: location.pathname, sessionExpired }}
            />
        );
    }
    return <Outlet />;
}
