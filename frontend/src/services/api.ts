import axios from "axios";

const api = axios.create({
    baseURL: "http://127.0.0.1:8080",
    headers: {
        Accept: "application/json"
    },
});

//Upload document
export const uploadDocument = async(file: File) => {
    const formData = new FormData();
    formData.append("file", file);

    const response = await api.post("/api/documents/upload", formData);
    return response.data;
};

//Get document details
export const getDocumentDetails = async (documentName: string) => {
    const response = await api.get(`/api/documents/${encodeURIComponent(documentName)}`);
    return response.data;
};

//Get all uploaded documents
export const listDocuments = async () => {
    const response = await api.get("/api/documents/");
    return response.data;
};

//Delete document
export const deleteDocument = async (
    documentName: string
) => {
    const response = await api.delete(`/api/documents/${encodeURIComponent(documentName)}`);
    return response.data;
}

export const askQuestion = async (question: string) => {
    const response = await api.post("/api/chat/ask", {
        question,
    });
    return response.data;
};

export default api;