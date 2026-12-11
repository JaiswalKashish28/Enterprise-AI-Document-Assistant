/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Outlet } from "react-router-dom";

import App from "./App";

const mocks = vi.hoisted(() => ({
    getDashboardData: vi.fn(),
    listDocuments: vi.fn(),
}));

vi.mock("./services/api", async (importOriginal) => {
    const actual = await importOriginal<typeof import("./services/api")>();
    return {
        ...actual,
        getDashboardData: mocks.getDashboardData,
        listDocuments: mocks.listDocuments,
    };
});

vi.mock("./auth/authContext", () => ({
    useAuth: () => ({
        status: "authenticated",
        sessionError: "",
        retrySessionRestore: vi.fn(),
        continueSignedOut: vi.fn(),
        user: { email: "user@example.com" },
        signOut: vi.fn(),
    }),
}));

vi.mock("./components/ProtectedRoute", () => ({
    default: () => <Outlet />,
}));

const dashboardData = {
    total_documents: 2,
    processed_documents: 2,
    knowledge_chunks: 4,
    recent_activity_count: 2,
    recent_activity: [],
    recent_documents: [
        {
            document_name: "policy.pdf",
            status: "completed",
            created_at: "2026-12-10T12:00:00+00:00",
            total_chunks: 3,
        },
    ],
};

const renderApp = () => render(
    <MemoryRouter initialEntries={["/"]}>
        <App />
    </MemoryRouter>,
);

beforeEach(() => {
    mocks.getDashboardData.mockResolvedValue(dashboardData);
    mocks.listDocuments.mockResolvedValue({
        documents: [
            { document_name: "policy.pdf", total_chunks: 3 },
            { document_name: "project-plan.txt", total_chunks: 1 },
        ],
    });
});

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Workspace dashboard navigation", () => {
    it("opens the upload picker from New Document", async () => {
        const clickPicker = vi.spyOn(HTMLInputElement.prototype, "click");

        renderApp();
        fireEvent.click(await screen.findByRole("button", { name: "New Document" }));

        expect(await screen.findByRole("heading", { name: "My Documents" })).toBeTruthy();
        await waitFor(() => expect(clickPicker).toHaveBeenCalledOnce());
    });

    it("searches the document list when submitted from the dashboard", async () => {
        renderApp();
        const search = await screen.findByRole("searchbox", { name: "Search documents" });
        fireEvent.change(search, { target: { value: "project" } });
        fireEvent.submit(screen.getByRole("search"));

        expect(await screen.findByText("project-plan.txt")).toBeTruthy();
        expect(screen.queryByText("policy.pdf")).toBeNull();
    });

    it("opens the full document list from View All", async () => {
        renderApp();
        fireEvent.click(await screen.findByRole("button", { name: /View All/ }));

        expect(await screen.findByRole("heading", { name: "My Documents" })).toBeTruthy();
        expect(await screen.findByText("policy.pdf")).toBeTruthy();
    });
});
