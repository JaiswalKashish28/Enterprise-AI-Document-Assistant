import axios from "axios";
import { useCallback, useEffect, useRef, useState } from "react";
import {
    deleteDocument,
    downloadDocument,
    getApiErrorMessage,
    getDocumentProcessingStatus,
    listDocuments,
    uploadDocument,
    viewDocument,
    type DocumentProcessingStatusResponse,
} from "../services/api";
import { pollDocumentProcessingStatus } from "../services/documentStatus";

interface Document {
    document_name: string;
    total_chunks: number;
    pages?: number[];
}

interface DocumentsProps {
    searchQuery?: string;
    autoOpenUpload?: boolean;
    onUploadPickerOpened?: () => void;
}

function Documents({
    searchQuery = "",
    autoOpenUpload = false,
    onUploadPickerOpened,
}: DocumentsProps) {
    const [documents, setDocuments] = useState<Document[]>([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState("");
    const [message, setMessage] = useState("");
    const [uploadStatus, setUploadStatus] = useState<DocumentProcessingStatusResponse | null>(null);
    const pollingController = useRef<AbortController | null>(null);
    const fileInputRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (autoOpenUpload) {
            fileInputRef.current?.click();
            onUploadPickerOpened?.();
        }
    }, [autoOpenUpload, onUploadPickerOpened]);

    const fetchDocuments = useCallback(async () => {
        try {
            setLoading(true);
            setError("");

            const data = await listDocuments();
            setDocuments(data.documents || []);
        } catch (err) {
            console.error(err);
            setError("Unable to load documents.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        let mounted = true;
        void (async () => {
            try {
                const data = await listDocuments();
                if (mounted) {
                    setDocuments(data.documents || []);
                }
            } catch (loadError) {
                console.error(loadError);
                if (mounted) {
                    setError("Unable to load documents.");
                }
            } finally {
                if (mounted) {
                    setLoading(false);
                }
            }
        })();
        return () => {
            mounted = false;
            pollingController.current?.abort();
        };
    }, []);

    const handleUpload = async (
        event: React.ChangeEvent<HTMLInputElement>
    ) => {
        const file = event.target.files?.[0];
        
        if(!file) return;
        pollingController.current?.abort();
        const controller = new AbortController();
        pollingController.current = controller;
        setUploading(true);
        setMessage("");
        setError("");
        setUploadStatus({
            document_name: file.name,
            status: "pending",
            error_message: null,
            total_chunks: 0,
        });

        let uploadSettled = false;
        let latestStatus: DocumentProcessingStatusResponse | null = null;
        const statusPromise = pollDocumentProcessingStatus({
            documentName: file.name,
            signal: controller.signal,
            isUploadSettled: () => uploadSettled,
            onStatus: (status) => {
                latestStatus = status;
                setUploadStatus(status);
            },
        }).catch(() => null);

        try {
            const result = await uploadDocument(file);
            uploadSettled = true;
            const status = await statusPromise;
            if (status?.status === "failed") {
                setError("");
                setMessage("");
            } else {
                if (status?.status !== "completed") {
                    setUploadStatus({
                        document_name: file.name,
                        status: "completed",
                        error_message: null,
                        total_chunks: result.total_chunks,
                    });
                }
                setMessage(result.message || "Document uploaded successfully!");
            }
            await fetchDocuments();
        } catch (uploadError) {
            uploadSettled = true;
            controller.abort();
            const status = await getDocumentProcessingStatus(file.name).catch(() => latestStatus);
            if (status) {
                setUploadStatus(status);
            }
            if (status?.status === "failed") {
                setError("");
                setMessage("");
            } else if (status?.status === "completed") {
                setError("");
                setMessage("Document uploaded successfully!");
            } else {
                const errorMessage = getApiErrorMessage(uploadError, "Document upload failed. Please try again.");
                if (axios.isAxiosError(uploadError) && uploadError.response) {
                    setUploadStatus({
                        document_name: file.name,
                        status: "failed",
                        error_message: errorMessage,
                        total_chunks: status?.total_chunks ?? 0,
                    });
                }
                setError(errorMessage);
            }
        } finally {
            controller.abort();
            if (pollingController.current === controller) {
                pollingController.current = null;
            }
            setUploading(false);
            event.target.value = "";
        }
    };

    const handleDelete = async(documentName: string) => {
        const confirmed = window.confirm(`Are you sure you want to delete ${documentName}?`);

        if (!confirmed) return;
        try {
            setError("");
            await deleteDocument(documentName);
            setMessage("Document deleted successfully!");
            await fetchDocuments();
        } catch (err) {
            console.error(err);
            setError("Unable to delete document.");
        }
    };

    const handleView = async (documentName: string) => {
        const previewWindow = window.open("about:blank", "_blank");
        if (!previewWindow) {
            setError("Allow pop-ups to view this document.");
            return;
        }

        try {
            setError("");
            const file = await viewDocument(documentName);
            const objectUrl = URL.createObjectURL(file);
            previewWindow.addEventListener("load", () => {
                previewWindow.addEventListener(
                    "pagehide",
                    () => URL.revokeObjectURL(objectUrl),
                    { once: true },
                );
            }, { once: true });
            previewWindow.location.href = objectUrl;
        } catch {
            previewWindow.close();
            setError("Unable to view document.");
        }
    };

    const handleDownload = async (documentName: string) => {
        try {
            setError("");
            const file = await downloadDocument(documentName);
            const objectUrl = URL.createObjectURL(file);
            const link = window.document.createElement("a");
            link.href = objectUrl;
            link.download = documentName;
            window.document.body.appendChild(link);
            link.click();
            link.remove();
            window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
        } catch {
            setError("Unable to download document.");
        }
    };

    const filteredDocuments = documents.filter((document) =>
        document.document_name.toLocaleLowerCase().includes(searchQuery.trim().toLocaleLowerCase()),
    );

    return (
        <div className="documents-page">
            <div className="documents-header">
                <div>
                    <h1>My Documents</h1>
                    <p>Upload and manage your knowledge base.</p>
                </div>
                <label className="upload-button">
                    {uploading ? "Processing...": "+ Upload Document"}
                    <input
                        ref={fileInputRef}
                        type="file"
                        accept=".pdf,.docx,.txt"
                        hidden
                        disabled={uploading}
                        onChange={handleUpload}
                    />
                </label>
            </div>

            {uploadStatus && (
                <p className={`upload-status ${uploadStatus.status}`} role="status" aria-live="polite">
                    {uploadStatus.status === "pending" && `Queued ${uploadStatus.document_name} for processing...`}
                    {uploadStatus.status === "processing" && `Processing ${uploadStatus.document_name}...`}
                    {uploadStatus.status === "completed" && `${uploadStatus.document_name} processed successfully.`}
                    {uploadStatus.status === "failed" && (
                        `Processing failed: ${uploadStatus.error_message || "Please try again."}`
                    )}
                </p>
            )}
            {message && <p className="success-message">{message}</p>}
            {error && <p className="error-message">{error}</p>}
            <div className="document-stats"><h3>Total Documents: {documents.length}</h3></div>

            {loading ? (
                <p>Loading documents...</p>
            ): documents.length === 0 ? (
                <div className="empty-documents">
                    <h3>No documents uploaded yet</h3>
                    <p>Upload your first document to get started.</p>
                </div> 
            ): filteredDocuments.length === 0 ? (
                <div className="empty-documents">
                    <h3>No documents match your search</h3>
                    <p>Try a different filename.</p>
                </div>
            ): (
                <div className="document-list">
                    {filteredDocuments.map((doc) => (
                        <div className="document-card" key={doc.document_name}>
                            <div>
                                <h3>{doc.document_name}</h3>
                                <p>{doc.total_chunks} knowledge chunks</p>
                            </div>
                            <div className="document-actions">
                                <button
                                    className="document-action"
                                    onClick={() => void handleView(doc.document_name)}
                                >
                                    View
                                </button>
                                <button
                                    className="document-action"
                                    onClick={() => void handleDownload(doc.document_name)}
                                >
                                    Download
                                </button>
                                <button
                                    className="document-action delete"
                                    onClick={() => handleDelete(doc.document_name)}
                                >
                                    Delete
                                </button>
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

export default Documents;