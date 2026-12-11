import { LayoutDashboard, MessageSquareText, Search, Files, BrainCircuit, LogOut } from 'lucide-react';
import "./App.css"
import Documents from './components/Documents';
import Dashboard from './components/Dashboard';
import AIAssistant from './pages/AIAssistant';
import { useState } from 'react';
import type { ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './auth/authContext';
import ProtectedRoute from './components/ProtectedRoute';
import Login from './pages/Login';
import Register from './pages/Register';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';

function App() {
  const { status, sessionError, retrySessionRestore, continueSignedOut } = useAuth();

  if (status === "loading") {
    return <main className="auth-state">Restoring your session...</main>;
  }
  if (status === "error") {
    return (
      <main className="auth-state">
        <section className="auth-state-card">
          <h1>Unable to restore your session</h1>
          <p>{sessionError}</p>
          <button className="primary-button auth-submit" onClick={() => void retrySessionRestore()}>Retry</button>
          <button className="auth-secondary-button" onClick={continueSignedOut}>Continue signed out</button>
        </section>
      </main>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<GuestRoute><Login /></GuestRoute>} />
      <Route path="/register" element={<GuestRoute><Register /></GuestRoute>} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<Workspace />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function GuestRoute({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user ? <Navigate to="/" replace /> : children;
}

function Workspace() {
  const { user, signOut } = useAuth();
  const [activePage, setActivePage] = useState("Dashboard");
  const [searchQuery, setSearchQuery] = useState("");
  const [autoOpenUpload, setAutoOpenUpload] = useState(false);

  const openNewDocument = () => {
    setAutoOpenUpload(true);
    setActivePage("Documents");
  };

  return (
    <div className="app-container">
      {/* Sidebar */}
      <aside className='sidebar'>
        <div className='brand'>
          <div className='brand-icon'>
            <BrainCircuit size={25} />
          </div>
          <div>
            <h2>DocuMind</h2>
            <span>AI DOCUMENT INTELLIGENCE</span>
          </div>
        </div>
        <div className='nav-section'>
          <p className='nav-heading'>WORKSPACE </p>
          <a className={`nav-link ${activePage === "Dashboard" ? "active" : ""}`} 
          onClick={() => setActivePage("Dashboard")}>
            <LayoutDashboard size={19} /> Dashboard
          </a>
          <a className={`nav-link ${activePage === "AI Assistant" ? "active" : ""}`} 
          onClick={() => setActivePage("AI Assistant")}>
            <MessageSquareText size={19} /> AI Assistant
          </a>
          <a className={`nav-link ${activePage === "Documents" ? "active" : ""}`} 
          onClick={() => setActivePage("Documents")}>
            <Files size={19} /> Documents 
          </a>
        </div>
        <div className='sidebar-bottom'>
          <div className='storage-card'>
            <BrainCircuit size={22} />
            <h4>AI Workspace</h4>
            <p>Your intelligent document companion.</p>
          </div>
          <div className='profile'>
            <div className='avatar'>{user?.email.charAt(0).toUpperCase() ?? "U"}</div>
            <div>
              <h4>{user?.email ?? "Workspace User"}</h4>
              <span>Personal Workspace</span>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className='main-content'>
        {/*Header */}
        <header className='topbar'>
          <div>
            <p className='breadcrumb'>Workspace / {activePage}</p>
          </div>
          <div className='topbar-actions'>
            <form
              className='search-box'
              role="search"
              onSubmit={(event) => {
                event.preventDefault();
                setActivePage("Documents");
              }}
            >
              <Search size={17} />
              <input
                type="search"
                aria-label="Search documents"
                placeholder='Search documents...'
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
              />
            </form>
            <button className='logout-button' onClick={signOut}>
              <LogOut size={17} /> Log out
            </button>
          </div>
        </header>

        {/* Dashboard */}
        {activePage === "Dashboard" ? (
          <Dashboard
            onNewDocument={openNewDocument}
            onViewAllDocuments={() => setActivePage("Documents")}
          />
        ): activePage === "Documents" ? (
          <Documents
            searchQuery={searchQuery}
            autoOpenUpload={autoOpenUpload}
            onUploadPickerOpened={() => setAutoOpenUpload(false)}
          />
        ): activePage === "AI Assistant" ? (
          <AIAssistant />
        ): (
          <div className='dashboard-content'>
            <h2>Page not found</h2>
          </div>
        )}
      </main>
    </div>
  );
}

export default App