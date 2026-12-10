/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DocumentProcessingStatusResponse } from "../services/api";
import type { pollDocumentProcessingStatus } from "../services/documentStatus";
import Documents from "./Documents";

const mocks = vi.hoisted(() => ({
    deleteDocument: vi.fn(),
    getApiErrorMessage: vi.fn(),
    getDocumentProcessingStatus: vi.fn(),
    listDocuments: vi.fn(),
    pollDocumentProcessingStatus: vi.fn(),
    uploadDocument: vi.fn(),
}));

vi.mock("../services/api", () => ({
    deleteDocument: mocks.deleteDocument,
    getApiErrorMessage: mocks.getApiErrorMessage,
    getDocumentProcessingStatus: mocks.getDocumentProcessingStatus,
    listDocuments: mocks.listDocuments,
    uploadDocument: mocks.uploadDocument,
}));

vi.mock("../services/documentStatus", () => ({
    pollDocumentProcessingStatus: mocks.pollDocumentProcessingStatus,
}));

const processingStatus: DocumentProcessingStatusResponse = {
    document_name: "report.txt",
    status: "processing",
    error_message: null,
    total_chunks: 0,
};

const completedStatus: DocumentProcessingStatusResponse = {
    document_name: "report.txt",
    status: "completed",
    error_message: null,
    total_chunks: 1,
};

const failedStatus: DocumentProcessingStatusResponse = {
    document_name: "report.txt",
    status: "failed",
    error_message: "The uploaded document is malformed or contains no extractable text.",
    total_chunks: 0,
};

beforeEach(() => {
    mocks.deleteDocument.mockResolvedValue({});
    mocks.getApiErrorMessage.mockImplementation((_error: unknown, fallback: string) => fallback);
    mocks.getDocumentProcessingStatus.mockResolvedValue(failedStatus);
    mocks.listDocuments.mockResolvedValue({ documents: [] });
    mocks.uploadDocument.mockResolvedValue({ message: "Document uploaded successfully.", total_chunks: 1 });
});

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Documents upload status", () => {
    it("shows processing while polling and success after completion", async () => {
        let resolveUpload!: (result: { message: string; total_chunks: number }) => void;
        let finishPolling!: () => void;
        mocks.uploadDocument.mockImplementation(
            () => new Promise((resolve) => {
                resolveUpload = resolve;
            }),
        );
        mocks.pollDocumentProcessingStatus.mockImplementation(
            async (options: Parameters<typeof pollDocumentProcessingStatus>[0]) => {
                options.onStatus(processingStatus);
                await new Promise<void>((resolve) => {
                    finishPolling = resolve;
                });
                options.onStatus(completedStatus);
                return completedStatus;
            },
        );

        const { container } = render(<Documents />);
        await screen.findByText("No documents uploaded yet");
        const input = container.querySelector<HTMLInputElement>('input[type="file"]');
        expect(input).not.toBeNull();
        fireEvent.change(input!, {
            target: { files: [new File(["document text"], "report.txt", { type: "text/plain" })] },
        });

        expect(screen.getByRole("status").textContent).toContain("Processing report.txt");
        resolveUpload({ message: "Document uploaded successfully.", total_chunks: 1 });
        finishPolling();

        expect(await screen.findByText("report.txt processed successfully.")).toBeTruthy();
        expect(await screen.findByText("Document uploaded successfully.")).toBeTruthy();
    });

    it("shows the safe failure returned by the status endpoint", async () => {
        mocks.uploadDocument.mockRejectedValue({
            response: { status: 400, data: { detail: "The uploaded document is invalid or unreadable." } },
        });
        mocks.pollDocumentProcessingStatus.mockImplementation(
            (options: Parameters<typeof pollDocumentProcessingStatus>[0]) => new Promise((_resolve, reject) => {
                options.signal.addEventListener(
                    "abort",
                    () => reject(new DOMException("Polling was cancelled.", "AbortError")),
                    { once: true },
                );
            }),
        );
        mocks.getDocumentProcessingStatus.mockResolvedValue(failedStatus);

        const { container } = render(<Documents />);
        await screen.findByText("No documents uploaded yet");
        const input = container.querySelector<HTMLInputElement>('input[type="file"]');
        expect(input).not.toBeNull();
        fireEvent.change(input!, {
            target: { files: [new File(["bad data"], "report.txt", { type: "text/plain" })] },
        });

        expect(
            await screen.findByText(
                "Processing failed: The uploaded document is malformed or contains no extractable text.",
            ),
        ).toBeTruthy();
        await waitFor(() => expect(mocks.getDocumentProcessingStatus).toHaveBeenCalledWith("report.txt"));
    });
});
