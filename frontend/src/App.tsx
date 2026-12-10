import { LayoutDashboard, FileText, MessageSquareText, Search, Bell, Upload, Files, BrainCircuit, ArrowUpRight, Clock3, CheckCircle2, Plus, LogOut } from 'lucide-react';
import "./App.css"
import Documents from './components/Documents';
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
            <div className='search-box'>
              <Search size={17} />
              <input placeholder='Search documents...'/>
            </div>
            <button className='icon-button'>
              <Bell size={19} />
            </button>
            <button className='logout-button' onClick={signOut}>
              <LogOut size={17} /> Log out
            </button>
          </div>
        </header>

        {/* Dashboard */}
        {activePage === "Dashboard" ? (
          <section className='dashboard-content'>
            <div className='welcome-section'>
              <div>
                <p className='eyebrow'>DOCUMENT INTELLIGENCE PLATFORM</p>
                <h1>Welcome to your Workspace.</h1>
                <p className='welcome-text'>Manage your documents and get intelligent answers using AI-powered search.</p>
              </div>
              <button className='primary-button'>
                <Plus size={18} />
                  New Document
              </button>
            </div>

            {/* Statistics*/}
            <div className='stats-grid'>
              <div className='stat-card'>
                <div className='stat-top'>
                  <span>Total Documents</span>
                  <Files size={21} />
                </div>
                <h2>0</h2>
                <p>Documents in your Workspace</p>
              </div>
              <div className='stat-card'>
                <div className='stat-top'>
                  <span>Processed Documents</span>
                  <CheckCircle2 size={21} />
                </div>
                <h2>0</h2>
                <p>Successfully processed</p>
              </div>
              <div className='stat-card'>
                <div className='stat-top'>
                  <span>Knowledge Chunks</span>
                  <BrainCircuit size={21} />
                </div>
                <h2>0</h2>
                <p>Available for AI retrieval</p>
              </div>
              <div className='stat-card'>
                <div className='stat-top'>
                  <span>Recent Activity</span>
                  <Clock3 size={21} />
                </div>
                <h2>--</h2>
                <p>Latest document activity</p>
              </div>
            </div>

            {/* Document Section*/}
            <div className='section-header'>
              <div>
                <h2>Recent Documents</h2>
                <p>Access your recently uploaded documents.</p>
              </div>
              <button className='text-button'>
                View all <ArrowUpRight size={16} />
              </button>
            </div>
            <div className='empty-state'>
              <div className='empty-icon'>
                <FileText size={32} />
              </div>
              <h3>No documents uploaded yet</h3>
              <p>Upload your first document to start exploring AI-powered document intelligence.</p>
              <button className='primary-button'>
                <Upload size={18} />
                Upload Document
              </button>
            </div>
          </section>
        ): activePage === "Documents" ? (
          <Documents />  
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