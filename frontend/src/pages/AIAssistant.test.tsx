/** @vitest-environment jsdom */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AIAssistant from "./AIAssistant";

const mocks = vi.hoisted(() => ({
    askQuestion: vi.fn(),
}));

vi.mock("../services/api", () => ({
    askQuestion: mocks.askQuestion,
}));

vi.mock("../auth/authContext", () => ({
    useAuth: () => ({ user: { id: 12 } }),
}));

afterEach(() => {
    cleanup();
    localStorage.clear();
    vi.clearAllMocks();
});

describe("Assistant source citations", () => {
    it("renders real page, paragraph/section, and line references without invented pages", async () => {
        Object.defineProperty(Element.prototype, "scrollIntoView", {
            configurable: true,
            value: vi.fn(),
        });
        mocks.askQuestion.mockResolvedValue({
            answer: "Answer",
            sources: [
                {
                    document_name: "policy.pdf",
                    page_number: 4,
                    text: "PDF source",
                },
                {
                    document_name: "policy.docx",
                    filename: "policy.docx",
                    page_number: null,
                    citation_reference: "Table 1, row 2 (Section: Leave Policy)",
                    table_references: [{ table_number: 1, row_number: 2 }],
                    text: "DOCX source",
                },
                {
                    document_name: "appendix.docx",
                    page_number: null,
                    citation_reference: "Paragraph 3 (Section: Appendix)",
                    text: "DOCX paragraph source",
                },
                {
                    document_name: "notes.txt",
                    page_number: null,
                    citation_reference: "Lines 8-9",
                    text: "TXT source",
                },
                {
                    document_name: "legacy.txt",
                    page_number: "Unknown",
                    text: "Legacy source",
                },
            ],
        });
        render(<AIAssistant />);

        fireEvent.change(
            screen.getByPlaceholderText("Ask a question about your documents..."),
            { target: { value: "What is in the files?" } },
        );
        fireEvent.click(document.querySelector(".chat-input-area button")!);

        expect(await screen.findByText("Page 4")).toBeTruthy();
        expect(screen.getByText("policy.docx - table 1, row 2")).toBeTruthy();
        expect(screen.getByText("Paragraph 3 (Section: Appendix)")).toBeTruthy();
        expect(screen.getByText("Lines 8-9")).toBeTruthy();
        expect(screen.queryByText(/Page (Unknown|null)/)).toBeNull();
        expect(screen.getByText("legacy.txt")).toBeTruthy();
    });
});
