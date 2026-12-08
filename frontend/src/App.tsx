import { Navigate, Route, Routes } from 'react-router-dom'

import { AuthProvider } from './auth/AuthContext'
import { AdminSchedulePage } from './pages/AdminSchedulePage'
import { AuditPage } from './pages/AuditPage'
import { DataPage } from './pages/DataPage'
import { DepartmentsPage } from './pages/DepartmentsPage'
import { DispatcherPage } from './pages/DispatcherPage'
import { ExportPage } from './pages/ExportPage'
import { GroupsPage } from './pages/GroupsPage'
import { LoginPage } from './pages/LoginPage'
import { SchedulePage } from './pages/SchedulePage'
import { SemesterPage } from './pages/SemesterPage'
import { UsersPage } from './pages/UsersPage'

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/" element={<SchedulePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/dispatcher" element={<AdminSchedulePage />} />
        {/* Тижнева сітка з точковими змінами на дату: скасування, перенесення, заміна. */}
        <Route path="/changes" element={<DispatcherPage />} />
        <Route path="/data" element={<DataPage />} />
        <Route path="/departments" element={<DepartmentsPage />} />
        <Route path="/groups" element={<GroupsPage />} />
        <Route path="/users" element={<UsersPage />} />
        <Route path="/semester" element={<SemesterPage />} />
        <Route path="/export" element={<ExportPage />} />
        <Route path="/audit" element={<AuditPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  )
}
