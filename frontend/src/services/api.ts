import axios from "axios";

export const ACCESS_TOKEN_KEY = "documind_access_token";
export const AUTH_SESSION_EXPIRED_EVENT = "documind:auth-session-expired";

const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL?.trim() || undefined,
    headers: {
        Accept: "application/json"
    },
});

export interface AuthUser {
    id: number;
    email: string;
    is_active: boolean;
    created_at: string;
}

interface LoginResponse {
    access_token: string;
    token_type: string;
}

interface RegisterResponse {
    message: string;
    user: AuthUser;
}

interface MessageResponse {
    message: string;
}

export type DocumentProcessingStatus = "pending" | "processing" | "completed" | "failed";

export interface DocumentProcessingStatusResponse {
    document_name: string;
    status: DocumentProcessingStatus;
    error_message: string | null;
    total_chunks: number;
}

export interface DashboardDocument {
    document_name: string;
    status: DocumentProcessingStatus;
    created_at: string | null;
    total_chunks: number;
}

export interface DashboardActivity {
    document_name: string;
    status: DocumentProcessingStatus;
    created_at: string | null;
}

export interface DashboardResponse {
    total_documents: number;
    processed_documents: number;
    knowledge_chunks: number;
    recent_activity_count: number;
    recent_activity: DashboardActivity[];
    recent_documents: DashboardDocument[];
}

export interface ListedDocument {
    document_name: string;
    total_chunks: number;
    pages?: number[];
}

interface ListedDocumentsResponse {
    total_documents: number;
    documents: ListedDocument[];
}

interface UploadDocumentResponse {
    message: string;
    document_name: string;
    total_chunks: number;
}

export const getAccessToken = () => window.localStorage.getItem(ACCESS_TOKEN_KEY);

export const setAccessToken = (token: string) => {
    window.localStorage.setItem(ACCESS_TOKEN_KEY, token);
};

export const clearAccessToken = () => {
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
};

api.interceptors.request.use((config) => {
    const token = getAccessToken();
    if (token) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
});

api.interceptors.response.use(
    (response) => response,
    (error: unknown) => {
        if (axios.isAxiosError(error) && error.response?.status === 401) {
            const isLoginRequest = error.config?.url?.includes("/api/auth/login");
            if (!isLoginRequest && getAccessToken()) {
                clearAccessToken();
                window.dispatchEvent(new Event(AUTH_SESSION_EXPIRED_EVENT));
            }
        }
        return Promise.reject(error);
    },
);

export const registerUser = async (email: string, password: string) => {
    const response = await api.post<RegisterResponse>("/api/auth/register", { email, password });
    return response.data;
};

export const loginUser = async (email: string, password: string) => {
    const response = await api.post<LoginResponse>("/api/auth/login", { email, password });
    return response.data;
};

export const getCurrentUser = async () => {
    const response = await api.get<AuthUser>("/api/auth/me");
    return response.data;
};

export const requestPasswordReset = async (email: string) => {
    const response = await api.post<MessageResponse>("/api/auth/forgot-password", { email });
    return response.data;
};

export const resetPassword = async (token: string, new_password: string) => {
    const response = await api.post<MessageResponse>("/api/auth/reset-password", { token, new_password });
    return response.data;
};

export const getApiErrorMessage = (error: unknown, fallback: string) => {
    if (axios.isAxiosError(error)) {
        const detail: unknown = error.response?.data?.detail;
        if (typeof detail === "string") {
            return detail;
        }
        if (Array.isArray(detail)) {
            const firstIssue: unknown = detail[0];
            if (
                typeof firstIssue === "object" &&
                firstIssue !== null &&
                "msg" in firstIssue &&
                typeof firstIssue.msg === "string"
            ) {
                return firstIssue.msg;
            }
        }
    }
    return fallback;
};

export const getLoginErrorMessage = (error: unknown) => {
    if (axios.isAxiosError(error)) {
        const status = error.response?.status;
        if (status === 400 || status === 401) {
            return "Email or password is incorrect.";
        }
        if (status !== undefined && status >= 500) {
            return "Sign-in is temporarily unavailable. Please try again shortly.";
        }
        if (!error.response) {
            return "Unable to connect. Check your internet connection and try again.";
        }
    }
    return "Unable to sign in. Please try again.";
};

//Upload document
export const uploadDocument = async(file: File): Promise<UploadDocumentResponse> => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await api.post<UploadDocumentResponse>("/api/documents/upload", formData);
    return response.data;
};

export const getDocumentProcessingStatus = async (documentName: string) => {
    const response = await api.get<DocumentProcessingStatusResponse>(
        `/api/documents/${encodeURIComponent(documentName)}/status`,
    );
    return response.data;
};

//Get document details
export const getDocumentDetails = async (documentName: string) => {
    const response = await api.get(`/api/documents/${encodeURIComponent(documentName)}`);
    return response.data;
};

//Get all uploaded documents
export const listDocuments = async () => {
    const response = await api.get<ListedDocumentsResponse>("/api/documents/");
    return response.data;
};

export const getDashboardData = async () => {
    const response = await api.get<DashboardResponse>("/api/documents/dashboard");
    return response.data;
};

//Delete document
export const deleteDocument = async (
    documentName: string
) => {
    const response = await api.delete(`/api/documents/${encodeURIComponent(documentName)}`);
    return response.data;
}

export const viewDocument = async (documentName: string) => {
    const response = await api.get<Blob>(
        `/api/documents/${encodeURIComponent(documentName)}/view`,
        { responseType: "blob" },
    );
    return response.data;
};

export const downloadDocument = async (documentName: string) => {
    const response = await api.get<Blob>(
        `/api/documents/${encodeURIComponent(documentName)}/download`,
        { responseType: "blob" },
    );
    return response.data;
};

export const askQuestion = async (question: string) => {
    const response = await api.post("/api/chat/ask", {
        question,
    });
    return response.data;
};

export default api;