/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { DocumentProcessingStatusResponse } from "../services/api";
import type { pollDocumentProcessingStatus } from "../services/documentStatus";
import Documents from "./Documents";

const mocks = vi.hoisted(() => ({
    deleteDocument: vi.fn(),
    downloadDocument: vi.fn(),
    getApiErrorMessage: vi.fn(),
    getDocumentProcessingStatus: vi.fn(),
    listDocuments: vi.fn(),
    pollDocumentProcessingStatus: vi.fn(),
    uploadDocument: vi.fn(),
    viewDocument: vi.fn(),
}));

vi.mock("../services/api", () => ({
    deleteDocument: mocks.deleteDocument,
    downloadDocument: mocks.downloadDocument,
    getApiErrorMessage: mocks.getApiErrorMessage,
    getDocumentProcessingStatus: mocks.getDocumentProcessingStatus,
    listDocuments: mocks.listDocuments,
    uploadDocument: mocks.uploadDocument,
    viewDocument: mocks.viewDocument,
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
    mocks.viewDocument.mockResolvedValue(new Blob(["preview"]));
    mocks.downloadDocument.mockResolvedValue(new Blob(["original"]));
});

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

describe("Documents upload status", () => {
    it("filters the document list using the dashboard search query", async () => {
        mocks.listDocuments.mockResolvedValue({
            documents: [
                { document_name: "policy.pdf", total_chunks: 2 },
                { document_name: "meeting-notes.docx", total_chunks: 1 },
            ],
        });

        render(<Documents searchQuery="MEETING" />);

        expect(await screen.findByText("meeting-notes.docx")).toBeTruthy();
        expect(screen.queryByText("policy.pdf")).toBeNull();
    });

    it("opens the upload picker when New Document navigates to this page", async () => {
        const pickerOpened = vi.fn();
        const clickPicker = vi.spyOn(HTMLInputElement.prototype, "click");

        render(
            <Documents
                autoOpenUpload
                onUploadPickerOpened={pickerOpened}
            />,
        );

        await waitFor(() => expect(clickPicker).toHaveBeenCalledOnce());
        expect(pickerOpened).toHaveBeenCalledOnce();
    });

    it("opens the authenticated view response in a browser tab", async () => {
        mocks.listDocuments.mockResolvedValue({
            documents: [{ document_name: "report.pdf", total_chunks: 1 }],
        });
        const previewWindow = {
            addEventListener: vi.fn(),
            close: vi.fn(),
            location: { href: "" },
        };
        vi.spyOn(window, "open").mockReturnValue(previewWindow as unknown as Window);
        vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:preview");

        render(<Documents />);
        fireEvent.click(await screen.findByRole("button", { name: "View" }));

        await waitFor(() => expect(mocks.viewDocument).toHaveBeenCalledWith("report.pdf"));
        expect(window.open).toHaveBeenCalledWith("about:blank", "_blank");
        expect(previewWindow.location.href).toBe("blob:preview");
    });

    it("downloads the original blob with the source filename", async () => {
        mocks.listDocuments.mockResolvedValue({
            documents: [{ document_name: "report.docx", total_chunks: 1 }],
        });
        const clickedAnchors: HTMLAnchorElement[] = [];
        vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
            clickedAnchors.push(this);
        });
        vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:download");

        render(<Documents />);
        fireEvent.click(await screen.findByRole("button", { name: "Download" }));

        await waitFor(() => expect(mocks.downloadDocument).toHaveBeenCalledWith("report.docx"));
        expect(clickedAnchors[0].download).toBe("report.docx");
        expect(clickedAnchors[0].href).toBe("blob:download");
    });

    it("keeps the existing delete action available beside view and download", async () => {
        mocks.listDocuments
            .mockResolvedValueOnce({
                documents: [{ document_name: "report.txt", total_chunks: 1 }],
            })
            .mockResolvedValue({ documents: [] });
        vi.spyOn(window, "confirm").mockReturnValue(true);

        render(<Documents />);
        expect(await screen.findByRole("button", { name: "View" })).toBeTruthy();
        expect(screen.getByRole("button", { name: "Download" })).toBeTruthy();
        fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

        await waitFor(() => expect(mocks.deleteDocument).toHaveBeenCalledWith("report.txt"));
        expect(await screen.findByText("Document deleted successfully!")).toBeTruthy();
    });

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
