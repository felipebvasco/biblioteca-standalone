import { Center, Loader } from '@mantine/core'
import { Navigate, Outlet, useLocation, useParams } from 'react-router'

import type { StaffRole } from '../api/auth'
import { ConsentGate } from '../components/ConsentGate'
import { NotFoundPage } from '../pages/NotFoundPage'
import { ActiveContextProvider } from './ActiveContextProvider'
import { useAuth } from './useAuth'

function FullPageLoader() {
  return (
    <Center h="60vh">
      <Loader />
    </Center>
  )
}

/** Pages that need a logged-in user. Others are sent to /login and come back afterwards. */
export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <FullPageLoader />
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return (
    <ConsentGate>
      <ActiveContextProvider>
        <Outlet />
      </ActiveContextProvider>
    </ConsentGate>
  )
}

/** Pages only for visitors who are not logged in (login, sign-up...). */
export function GuestOnly() {
  const { user, loading } = useAuth()
  if (loading) return <FullPageLoader />
  if (user) return <Navigate to="/" replace />
  return <Outlet />
}

/** Platform admin pages. The API checks this too; the guard just avoids broken screens. */
export function RequirePlatformAdmin() {
  const { user } = useAuth()
  return user?.is_platform_admin ? <Outlet /> : <NotFoundPage />
}

/** Pages under /library/:libraryId that need one of the given staff roles there. */
export function RequireLibraryRole({ roles }: { roles: StaffRole[] }) {
  const { user } = useAuth()
  const { libraryId } = useParams()
  const allowed = user?.staff_roles.some(
    (s) => String(s.library_id) === libraryId && roles.includes(s.role),
  )
  return allowed ? <Outlet /> : <NotFoundPage />
}
