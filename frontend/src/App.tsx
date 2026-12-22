import { Loader } from '@mantine/core'
import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'

import { GuestOnly, RequireAuth, RequireStaffRole } from './auth/guards'
import { DocumentHead } from './components/DocumentHead'
import { PageLoadBoundary } from './components/PageLoadBoundary'
import { AppLayout, PublicLayout } from './layout/AppLayout'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { BookDetailPage } from './pages/BookDetailPage'
import { BookFormPage } from './pages/BookFormPage'
import { CatalogPage } from './pages/CatalogPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { LibraryInfoPage } from './pages/LibraryInfoPage'
import { LibraryPrivacyPage } from './pages/LibraryPrivacyPage'
import { LegalDocumentPage } from './pages/LegalDocumentPage'
import { CirculationPage } from './pages/CirculationPage'
import { LibraryAuditPage } from './pages/LibraryAuditPage'
import { LibraryLoansPage } from './pages/LibraryLoansPage'
import { MemberPrivacyPage } from './pages/MemberPrivacyPage'
import { MembersPage } from './pages/MembersPage'
import { QueuesPage } from './pages/QueuesPage'
import { PreferencesPage } from './pages/PreferencesPage'
import { ProfilePage } from './pages/ProfilePage'
import { ConfirmEmailPage } from './pages/ConfirmEmailPage'
import { LibraryFinesPage } from './pages/LibraryFinesPage'
import { LibrarySettingsPage } from './pages/LibrarySettingsPage'
import { LoginPage } from './pages/LoginPage'
import { MyCardPage } from './pages/MyCardPage'
import { MyLoansPage } from './pages/MyLoansPage'
import { MagazineDetailPage } from './pages/MagazineDetailPage'
import { MagazineFormPage } from './pages/MagazineFormPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { LegalDocumentsPage } from './pages/LegalDocumentsPage'
import { LibraryDataPage } from './pages/LibraryDataPage'
import { RegisterPage } from './pages/RegisterPage'
import { ResendVerificationPage } from './pages/ResendVerificationPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { StaffPage } from './pages/StaffPage'
import { VerifyEmailPage } from './pages/VerifyEmailPage'

// The dashboard's charts (recharts) are heavy and only owners and managers use them:
// loaded on demand, so they don't slow down everyone else's first visit.
const DashboardPage = lazy(() =>
  import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })),
)

export default function App() {
  return (
    <>
      <DocumentHead />
      <Routes>
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="loans" element={<MyLoansPage />} />
          <Route path="card" element={<MyCardPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="preferences" element={<PreferencesPage />} />
          <Route path="library" element={<LibraryInfoPage />} />
          <Route path="library/privacy" element={<MemberPrivacyPage />} />
          <Route path="catalog" element={<CatalogPage />} />
          <Route path="catalog/:bookId" element={<BookDetailPage />} />
          <Route path="magazines/:magazineId" element={<MagazineDetailPage />} />
          <Route element={<RequireStaffRole roles={['owner', 'manager', 'worker']} />}>
            <Route path="staff/approvals" element={<ApprovalsPage />} />
            <Route path="staff/circulation" element={<CirculationPage />} />
            <Route path="staff/loans" element={<LibraryLoansPage />} />
            <Route path="staff/queues" element={<QueuesPage />} />
            <Route path="staff/members" element={<MembersPage />} />
            <Route path="staff/fines" element={<LibraryFinesPage />} />
            <Route path="staff/catalog/new" element={<BookFormPage />} />
            <Route path="staff/catalog/:bookId/edit" element={<BookFormPage />} />
            <Route path="staff/magazines/new" element={<MagazineFormPage />} />
            <Route path="staff/magazines/:magazineId/edit" element={<MagazineFormPage />} />
          </Route>
          <Route element={<RequireStaffRole roles={['owner', 'manager']} />}>
            <Route
              path="staff/dashboard"
              element={
                <PageLoadBoundary>
                  <Suspense fallback={<Loader my="md" />}>
                    <DashboardPage />
                  </Suspense>
                </PageLoadBoundary>
              }
            />
            <Route path="staff/settings" element={<LibrarySettingsPage />} />
            <Route path="staff/audit" element={<LibraryAuditPage />} />
            <Route path="staff/privacy" element={<LibraryPrivacyPage />} />
          </Route>
          <Route element={<RequireStaffRole roles={['owner']} />}>
            <Route path="staff/team" element={<StaffPage />} />
            <Route path="staff/library-data" element={<LibraryDataPage />} />
            <Route path="staff/legal" element={<LegalDocumentsPage />} />
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>

      <Route element={<PublicLayout />}>
        <Route element={<GuestOnly />}>
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
        </Route>
        {/* Reached from email links, whether or not someone is logged in. */}
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="confirm-email" element={<ConfirmEmailPage />} />
        <Route path="resend-verification" element={<ResendVerificationPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        {/* Readable by anyone, including from the consent screen. */}
        <Route path="terms" element={<LegalDocumentPage kind="terms" />} />
        <Route path="privacy" element={<LegalDocumentPage kind="privacy" />} />
      </Route>
    </Routes>
    </>
  )
}
