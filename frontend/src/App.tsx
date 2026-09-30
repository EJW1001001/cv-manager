import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Routes, Route } from 'react-router-dom'

import AppShell from './components/layout/AppShell'
import DashboardPage from './pages/dashboard/DashboardPage'
import ApplicationsPage from './pages/applications/ApplicationsPage'
import AddApplicationPage from './pages/add-application/AddApplicationPage'
import ProfilePage from './pages/profile/ProfilePage'
import AtsPage from './pages/ats/AtsPage'

const queryClient = new QueryClient()

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="applications" element={<ApplicationsPage />} />
            <Route path="applications/new" element={<AddApplicationPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="ats" element={<AtsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
