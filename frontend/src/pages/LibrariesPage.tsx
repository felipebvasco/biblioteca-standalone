import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ApiError } from '../api/client'
import { librariesApi, type JoinResult, type LibrarySummary } from '../api/libraries'
import { loansApi } from '../api/loans'
import { useActiveContext } from '../auth/useActiveContext'
import { useAuth } from '../auth/useAuth'
import { JoinConfirmModal } from '../components/JoinConfirmModal'
import { useApiData } from '../hooks/useApiData'

/** Browse active libraries; join immediately or leave. */
export function LibrariesPage() {
  const { t } = useTranslation()
  const { user, refresh } = useAuth()
  const { setActive } = useActiveContext()
  const [search, setSearch] = useState('')
  const [query] = useDebouncedValue(search, 300)
  const { data: libraries, reload } = useApiData(() => librariesApi.list(query), query)
  const [error, setError] = useState<string | null>(null)
  const [leaving, setLeaving] = useState<LibrarySummary | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [joining, setJoining] = useState<LibrarySummary | null>(null)
  const { data: open } = useApiData(
    () =>
      leaving
        ? Promise.all([loansApi.mine(), loansApi.myReservations()]).then(([loans, lines]) => ({
            onLoan: loans.filter((l) => l.library.id === leaving.id && l.status === 'active')
              .length,
            requests: loans.filter((l) => l.library.id === leaving.id && l.status === 'requested')
              .length,
            lines: lines.filter((r) => r.library.id === leaving.id).length,
          }))
        : Promise.resolve(null),
    `leave/${leaving?.id ?? ''}`,
  )

  async function joined(library: LibrarySummary, result: JoinResult | undefined) {
    setJoining(null)
    reload()
    if (result?.status === 'pending') {
      // Members aged 15-17: the library approves after meeting the guardian.
      notifications.show({ color: 'blue', message: result.detail, autoClose: 10000 })
      return
    }
    await refresh()
    setActive(`member:${library.id}`)
    notifications.show({ color: 'green', message: t('libraries.joined', { name: library.name }) })
  }

  async function leave(library: LibrarySummary) {
    setBusyId(library.id)
    setError(null)
    try {
      await librariesApi.leave(library.id)
      reload()
      await refresh()
      notifications.show({ color: 'green', message: t('libraries.left', { name: library.name }) })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setBusyId(null)
      setLeaving(null)
    }
  }

  function joinLabel(library: LibrarySummary) {
    return t(
      !user?.is_minor
        ? 'libraries.join'
        : library.request_status === 'rejected'
          ? 'libraries.requestAgain'
          : 'libraries.requestJoin',
    )
  }

  return (
    <Stack py="md">
      <Title order={2}>{t('libraries.title')}</Title>
      <Text c="dimmed">{t('libraries.subtitle')}</Text>

      {user && !user.profile_complete && (
        <Alert color="yellow">{t('libraries.profileIncomplete')}</Alert>
      )}
      {error && <Alert color="red">{error}</Alert>}

      <TextInput
        placeholder={t('libraries.searchPlaceholder')}
        aria-label={t('libraries.searchPlaceholder')}
        value={search}
        onChange={(e) => setSearch(e.currentTarget.value)}
      />

      {libraries === null ? (
        <Loader />
      ) : libraries.length === 0 ? (
        <Text c="dimmed">{t('libraries.empty')}</Text>
      ) : (
        <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
          {libraries.map((library) => (
            <Card key={library.id} withBorder>
              <Stack gap="xs" h="100%" justify="space-between">
                <div>
                  {/* Wraps, so a long badge ("Aguardando aprovação") goes under the name instead of being cut. */}
                  <Group justify="space-between" gap="xs">
                    <Text fw={600}>{library.name}</Text>
                    {library.is_member && (
                      <Badge color="lilac" style={{ flexShrink: 0 }}>
                        {t('libraries.memberBadge')}
                      </Badge>
                    )}
                    {!library.is_member && library.request_status === 'pending' && (
                      <Badge color="yellow" style={{ flexShrink: 0 }}>
                        {t('libraries.pendingBadge')}
                      </Badge>
                    )}
                  </Group>
                  <Text size="sm" c="dimmed">
                    {library.city} - {library.state}
                  </Text>
                  {!library.is_member && library.request_status === 'pending' && (
                    <Text size="sm" mt="xs">
                      {t('libraries.pendingHint')}
                    </Text>
                  )}
                  {!library.is_member && library.request_status === 'rejected' && (
                    <Alert color="red" mt="xs" p="xs">
                      {t('libraries.rejected', {
                        reason: library.rejection_reason,
                      })}
                    </Alert>
                  )}
                </div>
                <Button
                  component={Link}
                  to={`/libraries/${library.id}/catalog`}
                  variant="light"
                  color="lilac"
                >
                  {t('libraries.seeCatalog')}
                </Button>
                {library.is_member ? (
                  <Button
                    variant="light"
                    color="red"
                    loading={busyId === library.id}
                    onClick={() => setLeaving(library)}
                  >
                    {t('libraries.leave')}
                  </Button>
                ) : library.request_status === 'pending' ? null : (
                  <Button onClick={() => setJoining(library)}>{joinLabel(library)}</Button>
                )}
              </Stack>
            </Card>
          ))}
        </SimpleGrid>
      )}

      <JoinConfirmModal
        libraryId={joining?.id ?? null}
        libraryName={joining?.name ?? ''}
        label={joining ? joinLabel(joining) : ''}
        onClose={() => setJoining(null)}
        onJoined={(result) => (joining ? joined(joining, result) : undefined)}
        onError={(message) => {
          setJoining(null)
          setError(message)
        }}
      />

      <Modal
        opened={leaving !== null}
        onClose={() => setLeaving(null)}
        title={t('libraries.leaveTitle')}
      >
        <Stack>
          <Text>{t('libraries.leaveConfirm', { name: leaving?.name })}</Text>
          {open && open.onLoan > 0 && (
            <Alert color="red">{t('libraries.leaveOnLoan', { count: open.onLoan })}</Alert>
          )}
          {open && open.onLoan === 0 && open.requests + open.lines > 0 && (
            <Alert color="yellow">
              {[
                open.requests > 0 && t('libraries.leaveRequests', { count: open.requests }),
                open.lines > 0 && t('libraries.leaveLines', { count: open.lines }),
              ]
                .filter(Boolean)
                .join(' ')}
            </Alert>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setLeaving(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              disabled={!open || open.onLoan > 0}
              onClick={() => leaving && void leave(leaving)}
            >
              {t('libraries.leave')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  )
}
