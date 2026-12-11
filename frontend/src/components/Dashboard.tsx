import { useCallback, useEffect, useState } from "react";
import {
    Activity,
    ArrowUpRight,
    BrainCircuit,
    CheckCircle2,
    Clock3,
    FileText,
    Files,
    Plus,
    RefreshCw,
    Upload,
} from "lucide-react";
import { getDashboardData, type DashboardResponse, type DocumentProcessingStatus } from "../services/api";

interface DashboardProps {
    onNewDocument: () => void;
    onViewAllDocuments: () => void;
}

const formatDate = (value: string | null) => {
    if (!value) {
        return "Date unavailable";
    }

    const date = new Date(value);
    return Number.isNaN(date.getTime())
        ? "Date unavailable"
        : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};

const statusLabel = (status: DocumentProcessingStatus) => {
    switch (status) {
        case "completed":
            return "Processed";
        case "failed":
            return "Processing failed";
        case "processing":
            return "Processing";
        default:
            return "Queued";
    }
};

function Dashboard({ onNewDocument, onViewAllDocuments }: DashboardProps) {
    const [data, setData] = useState<DashboardResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    const loadDashboard = useCallback(async () => {
        setError("");
        try {
            setData(await getDashboardData());
        } catch {
            setError("Unable to load dashboard data.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        let mounted = true;
        getDashboardData()
            .then((result) => {
                if (mounted) {
                    setData(result);
                }
            })
            .catch(() => {
                if (mounted) {
                    setError("Unable to load dashboard data.");
                }
            })
            .finally(() => {
                if (mounted) {
                    setLoading(false);
                }
            });

        return () => {
            mounted = false;
        };
    }, []);

    const retryDashboard = async () => {
        setLoading(true);
        await loadDashboard();
    };

    const value = (count: number | undefined) => {
        if (loading) {
            return "…";
        }
        return count === undefined ? "—" : count.toLocaleString();
    };

    return (
        <section className="dashboard-content">
            <div className="welcome-section">
                <div>
                    <p className="eyebrow">DOCUMENT INTELLIGENCE PLATFORM</p>
                    <h1>Welcome to your Workspace.</h1>
                    <p className="welcome-text">
                        Manage your documents and get intelligent answers using AI-powered search.
                    </p>
                </div>
                <button className="primary-button" onClick={onNewDocument}>
                    <Plus size={18} />
                    New Document
                </button>
            </div>

            {error && (
                <div className="dashboard-error" role="alert">
                    <span>{error}</span>
                    <button className="text-button" onClick={() => void retryDashboard()}>
                        <RefreshCw size={15} /> Retry
                    </button>
                </div>
            )}

            <div className="stats-grid">
                <div className="stat-card">
                    <div className="stat-top"><span>Total Documents</span><Files size={21} /></div>
                    <h2>{value(data?.total_documents)}</h2>
                    <p>Documents in your workspace</p>
                </div>
                <div className="stat-card">
                    <div className="stat-top"><span>Processed Documents</span><CheckCircle2 size={21} /></div>
                    <h2>{value(data?.processed_documents)}</h2>
                    <p>Successfully processed</p>
                </div>
                <div className="stat-card">
                    <div className="stat-top"><span>Knowledge Chunks</span><BrainCircuit size={21} /></div>
                    <h2>{value(data?.knowledge_chunks)}</h2>
                    <p>Available for AI retrieval</p>
                </div>
                <div className="stat-card">
                    <div className="stat-top"><span>Recent Activity</span><Clock3 size={21} /></div>
                    <h2>{value(data?.recent_activity_count)}</h2>
                    <p>Uploads in the last 7 days</p>
                </div>
            </div>

            <div className="dashboard-panels">
                <section className="dashboard-panel">
                    <div className="section-header">
                        <div>
                            <h2>Recent Activity</h2>
                            <p>Latest document processing activity.</p>
                        </div>
                        <Activity size={19} aria-hidden="true" />
                    </div>
                    {loading ? (
                        <p className="dashboard-panel-message">Loading activity...</p>
                    ) : data?.recent_activity.length ? (
                        <div className="dashboard-activity-list">
                            {data.recent_activity.map((activity) => (
                                <div className="dashboard-activity-item" key={`${activity.document_name}-${activity.created_at}`}>
                                    <span className={`activity-status ${activity.status}`} aria-hidden="true">
                                        {activity.status === "completed" ? <CheckCircle2 size={17} /> : <Clock3 size={17} />}
                                    </span>
                                    <div className="dashboard-activity-copy">
                                        <strong>{activity.document_name}</strong>
                                        <span>{statusLabel(activity.status)}</span>
                                    </div>
                                    <time dateTime={activity.created_at ?? undefined}>{formatDate(activity.created_at)}</time>
                                </div>
                            ))}
                        </div>
                    ) : (
                        <p className="dashboard-panel-message">No document activity yet.</p>
                    )}
                </section>

                <section className="dashboard-panel">
                    <div className="section-header">
                        <div>
                            <h2>Recently Uploaded Documents</h2>
                            <p>Access your latest uploads.</p>
                        </div>
                        <button className="text-button" onClick={onViewAllDocuments}>
                            View All <ArrowUpRight size={16} />
                        </button>
                    </div>
                    {loading ? (
                        <p className="dashboard-panel-message">Loading documents...</p>
                    ) : data?.recent_documents.length ? (
                        <div className="dashboard-recent-list">
                            {data.recent_documents.map((document) => (
                                <div className="dashboard-recent-item" key={document.document_name}>
                                    <span className="dashboard-file-icon"><FileText size={18} /></span>
                                    <div className="dashboard-recent-copy">
                                        <strong>{document.document_name}</strong>
                                        <span>{document.total_chunks.toLocaleString()} knowledge chunks</span>
                                    </div>
                                    <time dateTime={document.created_at ?? undefined}>{formatDate(document.created_at)}</time>
                                </div>
                            ))}
                        </div>
                    ) : (
                        <div className="empty-state dashboard-empty-state">
                            <div className="empty-icon"><FileText size={32} /></div>
                            <h3>No documents uploaded yet</h3>
                            <p>Upload your first document to start exploring AI-powered document intelligence.</p>
                            <button className="primary-button" onClick={onNewDocument}>
                                <Upload size={18} />
                                Upload Document
                            </button>
                        </div>
                    )}
                </section>
            </div>
        </section>
    );
}

export default Dashboard;
