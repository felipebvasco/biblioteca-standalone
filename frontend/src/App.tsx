import { Loader } from '@mantine/core'
import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'

import { GuestOnly, RequireAuth, RequireLibraryRole, RequirePlatformAdmin } from './auth/guards'
import { PageLoadBoundary } from './components/PageLoadBoundary'
import { AppLayout, PublicLayout } from './layout/AppLayout'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { BookDetailPage } from './pages/BookDetailPage'
import { BookFormPage } from './pages/BookFormPage'
import { CatalogPage } from './pages/CatalogPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { LibrariesPage } from './pages/LibrariesPage'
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
import { PlatformAuditPage } from './pages/PlatformAuditPage'
import { PlatformLegalPage } from './pages/PlatformLegalPage'
import { PlatformLibrariesPage } from './pages/PlatformLibrariesPage'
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
    <Routes>
      <Route element={<RequireAuth />}>
        <Route element={<AppLayout />}>
          <Route index element={<HomePage />} />
          <Route path="libraries" element={<LibrariesPage />} />
          <Route path="loans" element={<MyLoansPage />} />
          <Route path="card" element={<MyCardPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="preferences" element={<PreferencesPage />} />
          <Route path="libraries/:libraryId" element={<LibraryInfoPage />} />
          <Route path="libraries/:libraryId/privacy" element={<MemberPrivacyPage />} />
          <Route path="libraries/:libraryId/catalog" element={<CatalogPage />} />
          <Route path="libraries/:libraryId/catalog/:bookId" element={<BookDetailPage />} />
          <Route
            path="libraries/:libraryId/magazines/:magazineId"
            element={<MagazineDetailPage />}
          />
          <Route element={<RequireLibraryRole roles={['owner', 'manager', 'worker']} />}>
            <Route path="library/:libraryId/approvals" element={<ApprovalsPage />} />
            <Route path="library/:libraryId/circulation" element={<CirculationPage />} />
            <Route path="library/:libraryId/loans" element={<LibraryLoansPage />} />
            <Route path="library/:libraryId/queues" element={<QueuesPage />} />
            <Route path="library/:libraryId/members" element={<MembersPage />} />
            <Route path="library/:libraryId/fines" element={<LibraryFinesPage />} />
            <Route path="library/:libraryId/catalog/new" element={<BookFormPage />} />
            <Route path="library/:libraryId/catalog/:bookId/edit" element={<BookFormPage />} />
            <Route path="library/:libraryId/magazines/new" element={<MagazineFormPage />} />
            <Route
              path="library/:libraryId/magazines/:magazineId/edit"
              element={<MagazineFormPage />}
            />
          </Route>
          <Route element={<RequireLibraryRole roles={['owner', 'manager']} />}>
            <Route
              path="library/:libraryId/dashboard"
              element={
                <PageLoadBoundary>
                  <Suspense fallback={<Loader my="md" />}>
                    <DashboardPage />
                  </Suspense>
                </PageLoadBoundary>
              }
            />
            <Route path="library/:libraryId/settings" element={<LibrarySettingsPage />} />
            <Route path="library/:libraryId/audit" element={<LibraryAuditPage />} />
            <Route path="library/:libraryId/privacy" element={<LibraryPrivacyPage />} />
          </Route>
          <Route element={<RequireLibraryRole roles={['owner']} />}>
            <Route path="library/:libraryId/staff" element={<StaffPage />} />
          </Route>
          <Route element={<RequirePlatformAdmin />}>
            <Route path="platform/libraries" element={<PlatformLibrariesPage />} />
            <Route path="platform/legal" element={<PlatformLegalPage />} />
            <Route path="platform/audit" element={<PlatformAuditPage />} />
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
  )
}
