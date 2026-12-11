import { useState, useEffect, useRef } from "react";
import { askQuestion } from "../services/api";
import {Send, Bot, User, FileText, Loader2, Pencil, Trash2, } from "lucide-react";
import { useAuth } from "../auth/authContext";

interface Source {
    document_name: string;
    filename?: string;
    page_number?: number | string | null;
    citation_reference?: string | null;
    table_references?: { table_number: number; row_number: number }[];
    text: string;
}
interface Message {
    role: "user" | "assistant";
    content: string;
    sources?: Source[];
}
interface Conversation {
    id: string;
    title: string;
    messages: Message[];
    updatedAt: string;
}

export default function AIAssistant() {
    const { user } = useAuth();
    const chatStorageKey = `documind_chat_${user?.id ?? "anonymous"}`;
    const conversationsStorageKey = `documind_conversations_${user?.id ?? "anonymous"}`;
    const [question, setQuestion] = useState("");
    const [messages, setMessages] = useState<Message[]>(() => {
        const savedMessages = localStorage.getItem(chatStorageKey);
        return savedMessages ? JSON.parse(savedMessages) : [];
    });
    const [loading, setLoading] = useState(false);
    const [conversations, setConversations] = useState<Conversation[]>(() => {
        const saved = localStorage.getItem(conversationsStorageKey);
        return saved ? JSON.parse(saved) : [];
    });
    const [activeConversationId, setActiveConverstionId] = useState<string | null>(null);

    useEffect(() => {
        localStorage.setItem(chatStorageKey, JSON.stringify(messages));
    }, [messages, chatStorageKey]);
    const messagesEndRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        localStorage.setItem(conversationsStorageKey, JSON.stringify(conversations));
    }, [conversations, conversationsStorageKey]);

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({
            behavior: "smooth",
        });
    }, [messages, loading]);
    const handleSend = async (prompt?: string) => {
        const currentQuestion = (prompt ?? question).trim();
        if (!currentQuestion || loading)
            return;
        if(!activeConversationId) {
            const newId = crypto.randomUUID();
            setActiveConverstionId(newId);
            setConversations((prev) => [
                {
                    id: newId,
                    title: currentQuestion.slice(0,40),
                    messages: [{
                        role: "user",
                        content: currentQuestion,
                    },],
                    updatedAt: new Date().toISOString(),
                },
                ...prev,
            ]);
        }
        setMessages((prev) => [
            ...prev, {role: "user", content: currentQuestion},
        ]);
        setQuestion("");
        setLoading(true);

        try {
            const data = await askQuestion(currentQuestion);
            setMessages((prev) => [
                ...prev,
                {role: "assistant", content: data.answer, sources: data.sources || [],},
            ]);
        } catch(error) {
            console.error("Chat error:", error);
            setMessages((prev) => [
                ...prev,
                {role: "assistant", content: "Unable to process your question. Please try again.",},
            ]);
        } finally {
            setLoading(false);
        }
    };

    const handleNewChat = () => {
        setMessages([]);
        setQuestion("");
        setActiveConverstionId(null);
    };

    const handleRenameConversation = (id: string) => {
        const conversation = conversations.find((chat) => chat.id === id);
        if (!conversation) return;
        const newTitle = window.prompt(
            "Enter a new conversation name:", conversation.title
        );
        if(newTitle === null || !newTitle.trim()) return;

        setConversations((prev) => prev.map((chat) => chat.id === id ? {...chat, title:newTitle.trim()}
    : chat));
    };

    const handleDeleteConversation = (id: string) => {
        const confirmed = window.confirm("Are you sure you want to delete this conversation?");
        if (!confirmed) return;
        setConversations((prev) => prev.filter((chat) => chat.id !== id));
        if(activeConversationId === id) {
            setActiveConverstionId(null);
            setMessages([]);
            setQuestion("");
        }
    };

    useEffect(() => {
        if(!activeConversationId) return;
        queueMicrotask(() => {
            setConversations((prev) => prev.map((conversation) => conversation.id === activeConversationId ? {
                ...conversation,
                messages,
                updatedAt: new Date().toISOString(),
            }: conversation
        ));
        });
    }, [messages, activeConversationId]);

    return (
        <div className="assistant-page">
            <div className="chat-sidebar">
                <button className="new-chat-button" onClick={handleNewChat}> +New Chat</button>
                <h3>Recent Chats</h3>
                <div className="conversation-list">
                    {conversations.length === 0 && (
                        <p className="no-conversations">No conversations yet</p>
                    )}
                    {conversations.map((conversation) => (
                        <div key={conversation.id} className={`conversation-row ${conversation.id === activeConversationId ? "active" : ""}`}>
                            <button className="conversation-item" onClick={() => {
                                setActiveConverstionId(conversation.id);
                                setMessages(conversation.messages);
                                setQuestion("");
                            }} >
                                <span>{conversation.title}</span>
                            </button>
                            <div className="conversation-actions">
                                <button className="conversation-action" title="Rename conversation" onClick={() =>
                                    handleRenameConversation(conversation.id)
                                }>
                                    <Pencil size={15} />
                                </button>
                                <button className="conversation-action delete" title="Delete conversation" onClick={() => 
                                handleDeleteConversation(conversation.id)
                                } >
                                    <Trash2 size={15} />
                                </button>
                            </div>
                        </div>
                    ))}
                </div>
            </div>
            <div className="assistant-main">
                <div className="assistant-header">
                    <div>
                        <h1>AI Assistant</h1>
                        <p>Ask questions about your uploaded documents.</p>
                    </div>
                    <button className="clear-chat-button" onClick={() => {
                        setMessages([]);
                        setQuestion("");
                    }}
                    disabled={loading || messages.length === 0}>
                        Clear Chat
                    </button>
                </div>
                <div className="chat-container">
                    <div className="chat-messages">
                        {messages.length === 0 && (
                            <div className="chat-empty">
                                <Bot size={42} />
                                <h2>How can I help you?</h2>
                                <p>Ask anything about your uploaded documents.</p>
                                <button className="suggested-question" onClick={() => 
                                    handleSend("What is the company policy about leave?")}
                                    disabled={loading}>
                                    What is the company policy about leave?
                                </button>
                            </div>
                        )}

                        {messages.map((message, index) => (
                            <div key={index} className={`message ${message.role}`}>
                                <div className="message-icon">
                                    {message.role === "user" ? (
                                        <User size={18} />
                                    ): (
                                        <Bot size={18} />
                                    )}
                                </div>
                                <div className="message-content">
                                    <p>{message.content}</p>
                                    {message.sources && message.sources.length > 0 && (
                                        <div className="sources">
                                            <h4> <FileText size={16} />Sources</h4>
                                            {message.sources.map((source, i) => {
                                                const tableReferences = (source.table_references || [])
                                                    .filter((reference) =>
                                                        Number.isInteger(reference.table_number) &&
                                                        Number.isInteger(reference.row_number),
                                                    )
                                                    .map((reference) =>
                                                        `table ${reference.table_number}, row ${reference.row_number}`,
                                                    );
                                                const tableCitation = tableReferences.length
                                                    ? `${source.filename || source.document_name} - ${tableReferences.join("; ")}`
                                                    : null;
                                                return (
                                                    <div className="source-item" key={i}>
                                                        <strong>{tableCitation || source.document_name}</strong>
                                                        {!tableCitation &&
                                                        typeof source.page_number === "number" &&
                                                        Number.isFinite(source.page_number) ? (
                                                            <span>Page {source.page_number}</span>
                                                        ) : !tableCitation && source.citation_reference ? (
                                                            <span>{source.citation_reference}</span>
                                                        ) : null}
                                                    </div>
                                                );
                                            })}
                                        </div>
                                    )}
                                </div>
                            </div>
                        ))}

                        {loading && (
                            <div className="loading-message">
                                <Loader2 size={18} className="spin" /> Analyzing your documents... 
                            </div>
                        )}
                        <div ref={messagesEndRef} />
                    </div>
                </div>
                <div className="chat-input-area">
                    <input type="text" placeholder="Ask a question about your documents..." value={question} 
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                        if(e.key === "Enter") handleSend();
                    }}
                    disabled = {loading}
                    />

                    <button onClick={() => handleSend()} disabled={loading || !question.trim()}>
                        <Send size={18} />
                    </button>
                </div>
            </div>
        </div>
    );
}
