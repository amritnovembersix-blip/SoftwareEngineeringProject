import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { AuthProvider, useAuth } from "./context/AuthContext.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import ClassPage from "./pages/ClassPage.jsx";
import StudentPage from "./pages/StudentPage.jsx";
import HelpPage from "./pages/HelpPage.jsx";
import ComparePage from "./pages/ComparePage.jsx";
import AssignmentsPage from "./pages/AssignmentsPage.jsx";

function MainApp() {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/classrooms/:classroomId/students/:studentId/*" element={<StudentPage />} />
        <Route path="/classrooms/:classroomId/*" element={<ClassPage />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/assignments" element={<AssignmentsPage />} />
        <Route path="/help" element={<HelpPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

function AppRoutes() {
  const { isAuthenticated } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={isAuthenticated ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route path="/*" element={<MainApp />} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  );
}