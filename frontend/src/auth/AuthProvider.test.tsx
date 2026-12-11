/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./AuthProvider";
import { useAuth } from "./authContext";
import Login from "../pages/Login";

const mocks = vi.hoisted(() => ({
    clearAccessToken: vi.fn(),
    getAccessToken: vi.fn(),
    getCurrentUser: vi.fn(),
    loginUser: vi.fn(),
    setAccessToken: vi.fn(),
}));

vi.mock("../services/api", () => ({
    AUTH_SESSION_EXPIRED_EVENT: "documind:auth-session-expired",
    clearAccessToken: mocks.clearAccessToken,
    getAccessToken: mocks.getAccessToken,
    getApiErrorMessage: (_error: unknown, fallback: string) => fallback,
    getCurrentUser: mocks.getCurrentUser,
    getLoginErrorMessage: () => "Email or password is incorrect.",
    loginUser: mocks.loginUser,
    setAccessToken: mocks.setAccessToken,
}));

function AppLikeAuthGate() {
    const { status } = useAuth();
    if (status === "loading") {
        return <main>Restoring your session...</main>;
    }
    return (
        <Routes>
            <Route path="/login" element={<Login />} />
        </Routes>
    );
}

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Login errors with the auth provider", () => {
    it("keeps the login page mounted and displays the inline message after auth failure", async () => {
        mocks.getAccessToken.mockReturnValue(null);
        mocks.loginUser.mockRejectedValue({
            isAxiosError: true,
            response: { status: 401 },
        });
        render(
            <MemoryRouter initialEntries={["/login"]}>
                <AuthProvider>
                    <AppLikeAuthGate />
                </AuthProvider>
            </MemoryRouter>,
        );

        fireEvent.change(screen.getByLabelText("Email address"), {
            target: { value: "person@example.com" },
        });
        fireEvent.change(screen.getByLabelText("Password"), {
            target: { value: "wrong-password" },
        });
        fireEvent.submit(screen.getByRole("button", { name: "Sign in" }).closest("form")!);

        const alert = await screen.findByRole("alert");
        expect(alert.textContent).toContain("Email or password is incorrect.");
        expect(window.getComputedStyle(alert).display).toBe("block");
        expect(screen.getByRole("heading", { name: "Welcome back" })).toBeTruthy();
    });
});
