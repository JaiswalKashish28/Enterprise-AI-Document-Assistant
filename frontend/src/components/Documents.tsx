import { useEffect, useState } from "react";
import { uploadDocument, listDocuments, deleteDocument } from "../services/api";

interface Document {
    document_name: string;
    total_chunks: number;
    pages?: number[];
}

function Documents() {
    const [documents, setDocuments] = useState<Document[]>([]);
    const [loading, setLoading] = useState(true);
    const [uploading, setUploading] = useState(false);
    const [error, setError] = useState("");
    const [message, setMessage] = useState("");

    const fetchDocuments = async () => {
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
    };
    useEffect(() => {
        void (async () => {
            try {
                const data = await listDocuments();
                setDocuments(data.documents || []);
            } catch (err) {
                console.error(err);
                setError("Unable to load documents.");
            } finally {
                setLoading(false);
            }
        })();
    }, []);

    const handleUpload = async (
        event: React.ChangeEvent<HTMLInputElement>
    ) => {
        const file = event.target.files?.[0];
        
        if(!file) return;
        setUploading(true);
        setMessage("");
        setError("");

        try {
            const result = await uploadDocument(file);
            setMessage(result.message || "Document uploaded successfully!");
            await fetchDocuments();
        } catch (err) {
            console.error(err);
            setError("Document upload failed. Please try again.");
        } finally {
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

    return (
        <div className="documents-page">
            <div className="documents-header">
                <div>
                    <h1>My Documents</h1>
                    <p>Upload and manage your Knowledge base.</p>
                </div>
                <label className="upload-button">
                    {uploading ? "Uploading...": "+ Upload Document"}
                    <input type="file" accept=".pdf,.docx,.txt" hidden disabled={uploading} onChange={handleUpload} />
                </label>
            </div>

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
            ): (
                <div className="document-list">
                    {documents.map((doc) => (
                        <div className="document-card" key={doc.document_name}>
                            <div>
                                <h3>{doc.document_name}</h3>
                                <p>{doc.total_chunks} knowledge chunks</p>
                            </div>
                            <button onClick={() => handleDelete(doc.document_name)}>
                                Delete
                            </button>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
}

export default Documents;