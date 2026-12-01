import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import { AuthProvider, useAuth } from "./context/AuthContext.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import ClassPage from "./pages/ClassPage.jsx";
import StudentPage from "./pages/StudentPage.jsx";
import HelpPage from "./pages/HelpPage.jsx";
import ComparePage from "./pages/ComparePage.jsx";
import MyProgressPage from "./pages/MyProgressPage.jsx";
import PrincipalHome from "./pages/PrincipalHome.jsx";
import GradeComparePage from "./pages/GradeComparePage.jsx";
import StandardsPage from "./pages/StandardsPage.jsx";
import ReviewQualityPage from "./pages/ReviewQualityPage.jsx";
import FirstLoginGuide from "./components/FirstLoginGuide.jsx";
import AssignmentsPage from "./pages/AssignmentsPage.jsx";

function MainApp() {
  const { isAuthenticated, isStudent, isAdmin } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;

  if (isStudent) {
    // a student sees only their own progress and the guide.
    return (
      <Layout>
        <FirstLoginGuide />
        <Routes>
          <Route path="/me/*" element={<MyProgressPage />} />
          <Route path="/help" element={<HelpPage />} />
          <Route path="/standards" element={<StandardsPage />} />
          <Route path="*" element={<Navigate to="/me" replace />} />
        </Routes>
      </Layout>
    );
  }

  return (
    <Layout>
      <FirstLoginGuide />
      <Routes>
        <Route path="/" element={isAdmin ? <PrincipalHome /> : <DashboardPage />} />
        <Route path="/grades/:grade" element={<GradeComparePage />} />
        <Route path="/standards" element={<StandardsPage />} />
        <Route path="/classrooms/:classroomId/students/:studentId/*" element={<StudentPage />} />
        <Route path="/classrooms/:classroomId/*" element={<ClassPage />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/assignments" element={<AssignmentsPage />} />
        <Route path="/review-quality" element={isAdmin ? <ReviewQualityPage /> : <Navigate to="/" replace />} />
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