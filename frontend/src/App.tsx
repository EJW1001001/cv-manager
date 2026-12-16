import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Routes, Route } from 'react-router-dom'

import AppShell from './components/layout/AppShell'
import DashboardPage from './pages/dashboard/DashboardPage'
import ApplicationsPage from './pages/applications/ApplicationsPage'
import AddApplicationPage from './pages/add-application/AddApplicationPage'
import ProfilePage from './pages/profile/ProfilePage'
import AtsPage from './pages/ats/AtsPage'
import JobSitesPage from './pages/job-sites/JobSitesPage'
import InboxPage from './pages/inbox/InboxPage'
import LoginPage from './pages/login/LoginPage'
import RegisterPage from './pages/register/RegisterPage'
import { AuthProvider, RequireAuth } from './components/auth/AuthProvider'

const queryClient = new QueryClient()

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
        <Routes>
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route element={<RequireAuth />}>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="applications" element={<ApplicationsPage />} />
            <Route path="applications/new" element={<AddApplicationPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="ats" element={<AtsPage />} />
            <Route path="job-sites" element={<JobSitesPage />} />
            <Route path="inbox" element={<InboxPage />} />
          </Route>
          </Route>
        </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
