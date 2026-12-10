import axios from "axios";
import { getDocumentProcessingStatus, type DocumentProcessingStatusResponse } from "./api";

const POLL_INTERVAL_MS = 1000;
const POLL_TIMEOUT_MS = 5 * 60 * 1000;

interface PollOptions {
    documentName: string;
    signal: AbortSignal;
    isUploadSettled: () => boolean;
    onStatus: (status: DocumentProcessingStatusResponse) => void;
    pollIntervalMs?: number;
    timeoutMs?: number;
}

function waitForNextPoll(signal: AbortSignal, intervalMs: number): Promise<void> {
    return new Promise((resolve, reject) => {
        const timer = window.setTimeout(() => {
            signal.removeEventListener("abort", onAbort);
            resolve();
        }, intervalMs);
        const onAbort = () => {
            window.clearTimeout(timer);
            signal.removeEventListener("abort", onAbort);
            reject(new DOMException("Status polling was cancelled.", "AbortError"));
        };
        if (signal.aborted) {
            onAbort();
            return;
        }
        signal.addEventListener("abort", onAbort, { once: true });
    });
}

export async function pollDocumentProcessingStatus({
    documentName,
    signal,
    isUploadSettled,
    onStatus,
    pollIntervalMs = POLL_INTERVAL_MS,
    timeoutMs = POLL_TIMEOUT_MS,
}: PollOptions): Promise<DocumentProcessingStatusResponse> {
    const deadline = Date.now() + timeoutMs;
    let observedCurrentAttempt = false;

    while (Date.now() < deadline) {
        if (signal.aborted) {
            throw new DOMException("Status polling was cancelled.", "AbortError");
        }

        try {
            const status = await getDocumentProcessingStatus(documentName);
            if (signal.aborted) {
                throw new DOMException("Status polling was cancelled.", "AbortError");
            }
            if (status.status === "pending" || status.status === "processing") {
                observedCurrentAttempt = true;
                onStatus(status);
            } else if (observedCurrentAttempt || isUploadSettled()) {
                onStatus(status);
                return status;
            }
        } catch (error) {
            if (!axios.isAxiosError(error) || error.response?.status !== 404) {
                throw error;
            }
        }

        await waitForNextPoll(signal, pollIntervalMs);
    }

    throw new Error("Timed out while waiting for document processing status.");
}
