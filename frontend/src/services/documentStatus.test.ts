/** @vitest-environment jsdom */
import axios from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DocumentProcessingStatusResponse } from "./api";
import { pollDocumentProcessingStatus } from "./documentStatus";

const mocks = vi.hoisted(() => ({
    getDocumentProcessingStatus: vi.fn(),
}));

vi.mock("./api", () => ({
    getDocumentProcessingStatus: mocks.getDocumentProcessingStatus,
}));

const completedStatus: DocumentProcessingStatusResponse = {
    document_name: "report.txt",
    status: "completed",
    error_message: null,
    total_chunks: 2,
};

const processingStatus: DocumentProcessingStatusResponse = {
    ...completedStatus,
    status: "processing",
    total_chunks: 0,
};

afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.clearAllMocks();
});

describe("pollDocumentProcessingStatus", () => {
    it("ignores an earlier completed status until this upload starts processing", async () => {
        vi.useFakeTimers();
        mocks.getDocumentProcessingStatus
            .mockResolvedValueOnce(completedStatus)
            .mockResolvedValueOnce(processingStatus)
            .mockResolvedValueOnce(completedStatus);
        const observed: DocumentProcessingStatusResponse[] = [];

        const resultPromise = pollDocumentProcessingStatus({
            documentName: "report.txt",
            signal: new AbortController().signal,
            isUploadSettled: () => false,
            onStatus: (status) => observed.push(status),
            pollIntervalMs: 10,
            timeoutMs: 100,
        });
        await vi.advanceTimersByTimeAsync(20);

        await expect(resultPromise).resolves.toEqual(completedStatus);
        expect(observed).toEqual([processingStatus, completedStatus]);
    });

    it("retries status lookups while the server has not created a record yet", async () => {
        vi.useFakeTimers();
        const notFound = new Error("not found");
        vi.spyOn(axios, "isAxiosError").mockReturnValue(true);
        Object.assign(notFound, { response: { status: 404 } });
        mocks.getDocumentProcessingStatus
            .mockRejectedValueOnce(notFound)
            .mockResolvedValueOnce(completedStatus);

        const resultPromise = pollDocumentProcessingStatus({
            documentName: "report.txt",
            signal: new AbortController().signal,
            isUploadSettled: () => true,
            onStatus: vi.fn(),
            pollIntervalMs: 10,
            timeoutMs: 100,
        });
        await vi.advanceTimersByTimeAsync(10);

        await expect(resultPromise).resolves.toEqual(completedStatus);
    });
});
