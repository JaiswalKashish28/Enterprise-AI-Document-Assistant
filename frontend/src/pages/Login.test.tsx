/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import Login from "./Login";

const mocks = vi.hoisted(() => ({ signIn: vi.fn() }));

vi.mock("../auth/authContext", () => ({
    useAuth: () => ({ signIn: mocks.signIn }),
}));

function renderLogin(initialEntry = "/login") {
    return render(
        <MemoryRouter initialEntries={[initialEntry]}>
            <Routes>
                <Route path="/login" element={<Login />} />
                <Route path="/" element={<p>Workspace</p>} />
            </Routes>
        </MemoryRouter>,
    );
}

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Login error handling", () => {
    it("does not label a fresh unauthenticated visit as an expired session", () => {
        renderLogin();

        expect(screen.queryByRole("alert")).toBeNull();
    });

    it("shows a safe invalid-credentials message and remains on the login page", async () => {
        mocks.signIn.mockRejectedValue({
            isAxiosError: true,
            response: {
                status: 401,
                data: { detail: "internal traceback and credential details" },
            },
        });
        renderLogin();

        fireEvent.change(screen.getByLabelText("Email address"), {
            target: { value: "person@example.com" },
        });
        fireEvent.change(screen.getByLabelText("Password"), {
            target: { value: "incorrect-password" },
        });
        fireEvent.submit(screen.getByRole("button", { name: "Sign in" }).closest("form")!);

        expect((await screen.findByRole("alert")).textContent).toContain(
            "Email or password is incorrect.",
        );
        expect(screen.queryByText("internal traceback and credential details")).toBeNull();
        expect(screen.getByRole("heading", { name: "Welcome back" })).toBeTruthy();
    });

    it.each([
        [
            "server",
            { isAxiosError: true, response: { status: 503, data: { detail: "private server detail" } } },
            "Sign-in is temporarily unavailable. Please try again shortly.",
        ],
        [
            "network",
            { isAxiosError: true, request: {} },
            "Unable to connect. Check your internet connection and try again.",
        ],
    ])("shows a safe %s failure message", async (_kind, failure, expectedMessage) => {
        mocks.signIn.mockRejectedValue(failure);
        renderLogin();

        fireEvent.submit(screen.getByRole("button", { name: "Sign in" }).closest("form")!);

        expect((await screen.findByRole("alert")).textContent).toContain(expectedMessage);
        expect(screen.queryByText("private server detail")).toBeNull();
    });

    it("clears the prior error on retry and navigates after successful login", async () => {
        mocks.signIn.mockRejectedValueOnce({
            isAxiosError: true,
            response: { status: 401 },
        }).mockResolvedValueOnce(undefined);
        renderLogin();
        const form = screen.getByRole("button", { name: "Sign in" }).closest("form")!;

        fireEvent.submit(form);
        expect(await screen.findByRole("alert")).toBeTruthy();
        fireEvent.submit(form);

        await waitFor(() => expect(screen.getByText("Workspace")).toBeTruthy());
        expect(screen.queryByRole("alert")).toBeNull();
    });

    it("shows an inline session-expired notice", () => {
        render(
            <MemoryRouter initialEntries={[{
                pathname: "/login",
                state: { sessionExpired: true, from: "/workspace" },
            }]}>
                <Routes>
                    <Route path="/login" element={<Login />} />
                </Routes>
            </MemoryRouter>,
        );

        expect(screen.getByRole("alert").textContent).toContain(
            "Your session expired. Please sign in again.",
        );
    });
});
