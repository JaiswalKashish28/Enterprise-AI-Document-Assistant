/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DashboardResponse } from "../services/api";
import Dashboard from "./Dashboard";

const mocks = vi.hoisted(() => ({
    getDashboardData: vi.fn(),
}));

vi.mock("../services/api", () => ({
    getDashboardData: mocks.getDashboardData,
}));

const dashboardData: DashboardResponse = {
    total_documents: 3,
    processed_documents: 2,
    knowledge_chunks: 17,
    recent_activity_count: 1,
    recent_activity: [
        {
            document_name: "policy.pdf",
            status: "completed",
            created_at: "2026-12-10T12:00:00+00:00",
        },
        {
            document_name: "broken.txt",
            status: "failed",
            created_at: "2026-12-09T12:00:00+00:00",
        },
    ],
    recent_documents: [
        {
            document_name: "policy.pdf",
            status: "completed",
            created_at: "2026-12-10T12:00:00+00:00",
            total_chunks: 4,
        },
    ],
};

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Dashboard", () => {
    it("renders real metrics, activity, and recent documents", async () => {
        mocks.getDashboardData.mockResolvedValue(dashboardData);

        const { container } = render(
            <Dashboard onNewDocument={vi.fn()} onViewAllDocuments={vi.fn()} />,
        );

        await screen.findAllByText("policy.pdf");
        expect(Array.from(container.querySelectorAll(".stat-card h2")).map((item) => item.textContent)).toEqual([
            "3",
            "2",
            "17",
            "1",
        ]);
        expect(screen.getByText("Processing failed")).toBeTruthy();
        expect(screen.getByText("4 knowledge chunks")).toBeTruthy();
    });

    it("connects New Document and View All to their navigation actions", async () => {
        mocks.getDashboardData.mockResolvedValue(dashboardData);
        const onNewDocument = vi.fn();
        const onViewAllDocuments = vi.fn();

        render(<Dashboard onNewDocument={onNewDocument} onViewAllDocuments={onViewAllDocuments} />);
        fireEvent.click(await screen.findByRole("button", { name: "New Document" }));
        fireEvent.click(screen.getByRole("button", { name: /View All/ }));

        expect(onNewDocument).toHaveBeenCalledOnce();
        expect(onViewAllDocuments).toHaveBeenCalledOnce();
    });

    it("reports dashboard API errors and can retry", async () => {
        mocks.getDashboardData
            .mockRejectedValueOnce(new Error("network"))
            .mockResolvedValueOnce(dashboardData);

        render(<Dashboard onNewDocument={vi.fn()} onViewAllDocuments={vi.fn()} />);
        expect(await screen.findByRole("alert")).toBeTruthy();
        expect(Array.from(document.querySelectorAll(".stat-card h2")).map((item) => item.textContent)).toEqual([
            "—",
            "—",
            "—",
            "—",
        ]);
        fireEvent.click(screen.getByRole("button", { name: /Retry/ }));

        await waitFor(() => expect(screen.getAllByText("policy.pdf")).toHaveLength(2));
        expect(mocks.getDashboardData).toHaveBeenCalledTimes(2);
    });
});
