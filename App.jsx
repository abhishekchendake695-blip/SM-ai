// Route table and access guards
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { ScanFace } from 'lucide-react';
import { Layout } from './components';
import { useAuth } from './ui';
import { Login, Dashboard, Students } from './pages-home';
import { Recognition, Attendance } from './pages-attendance';
import { Analytics, MLStudio, Reports, Audit, Settings } from './pages-insights';

function Splash() {
  return (
    <div className="grid min-h-screen place-items-center bg-slate-50 dark:bg-[#070b16]">
      <div className="flex flex-col items-center gap-3">
        <span className="grid h-12 w-12 animate-pulse place-items-center rounded-2xl bg-gradient-to-br from-brand-500 to-violet-500 text-white">
          <ScanFace size={22} />
        </span>
        <p className="text-sm muted">Starting SmartAttend AI…</p>
      </div>
    </div>
  );
}

function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Splash />;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  return children;
}

function RequireRole({ children, adminOnly, staffOnly }) {
  const { isAdmin, isStaff } = useAuth();
  if (adminOnly && !isAdmin) return <Navigate to="/" replace />;
  if (staffOnly && !isStaff) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="/students" element={<Students />} />
        <Route path="/recognition" element={<RequireRole staffOnly><Recognition /></RequireRole>} />
        <Route path="/attendance" element={<Attendance />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="/ml" element={<MLStudio />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/audit" element={<RequireRole adminOnly><Audit /></RequireRole>} />
        <Route path="/settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
