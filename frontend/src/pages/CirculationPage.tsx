import {
  Anchor,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import { loansApi, type CopyLookup, type StaffLoan } from '../api/loans'
import { useLibrary } from '../auth/useLibrary'
import { LoanCheckModal as CheckModal, type Check } from '../components/LoanCheckModal'
import { LoanRow, MemberPanel } from '../components/MemberPanel'
import { BarcodeIcon, QrIcon, SearchIcon } from '../components/icons'
import { QrScanModal } from '../components/QrScanModal'
import { useApiData } from '../hooks/useApiData'
import { formatCpf } from '../utils/br'
import { issueLabel } from '../utils/issues'

/** The counter: hand over requested items, register returns, see what is late. */
export function CirculationPage() {
  const { t } = useTranslation()
  const { library } = useLibrary()
  const libraryName = library?.branding.name
  const [version, setVersion] = useState(0)
  const [memberId, setMemberId] = useState<number | null>(null)
  const [copy, setCopy] = useState<CopyLookup | null>(null)
  const [check, setCheck] = useState<Check | null>(null)

  const { data: overview } = useApiData(
    () => loansApi.overview(),
    `${version}`,
    { refreshOnFocus: true },
  )
  const { data: panel } = useApiData(
    () => (memberId ? loansApi.member(memberId) : Promise.resolve(null)),
    `${memberId}/${version}`,
  )

  async function refresh() {
    setVersion((v) => v + 1)
    if (copy) {
      setCopy(await loansApi.findCopy(copy.registration_number).catch(() => null))
    }
  }

  async function cancel(loan: StaffLoan) {
    try {
      await loansApi.staffCancel(loan.id)
      notifications.show({ color: 'green', message: t('circulation.cancelled') })
      void refresh()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  const rowProps = {
    onPickup: (loan: StaffLoan) => setCheck({ loan, action: 'pickup' }),
    onReturn: (loan: StaffLoan) => setCheck({ loan, action: 'return' }),
    onCancel: (loan: StaffLoan) => void cancel(loan),
  }

  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('circulation.title')}</Title>
        <Text c="dimmed">{libraryName}</Text>
      </div>

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <MemberSearch onSelect={setMemberId} />
        <CopySearch onFound={setCopy} />
      </SimpleGrid>

      {memberId && panel === null && <Loader size="sm" />}
      {panel && (
        <Card>
          <MemberPanel
            panel={panel}
            rowProps={rowProps}
            onChange={() => void refresh()}
            onClose={() => setMemberId(null)}
          />
        </Card>
      )}

      {copy && (
        <Card>
          <Stack gap="sm">
            <Group justify="space-between">
              <div>
                <Title order={4}>
                  {formatRegistration(copy.registration_number)} · {copy.title}
                </Title>
                <Text size="sm" c="dimmed">
                  {copy.kind === 'issue' ? issueLabel(copy.detail, t) : copy.detail}{' '}
                  · {t(`catalog.condition.${copy.condition}`)}
                  {!copy.is_active && ` · ${t('catalog.inactive')}`}
                </Text>
              </div>
              <Button variant="subtle" size="xs" onClick={() => setCopy(null)}>
                {t('circulation.close')}
              </Button>
            </Group>
            {copy.loan ? (
              <LoanRow loan={copy.loan} showMember {...rowProps} />
            ) : (
              <Text c="dimmed">{t('circulation.copyFree')}</Text>
            )}
          </Stack>
        </Card>
      )}

      <SimpleGrid cols={{ base: 1, md: 2 }} mt="md">
        <Stack gap="sm">
          <Title order={4}>
            {t('circulation.pickups')} {overview && `(${overview.totals.pickups})`}
          </Title>
          {overview === null ? (
            <Loader size="sm" />
          ) : overview.pickups.length === 0 ? (
            <Text c="dimmed">{t('circulation.noPickups')}</Text>
          ) : (
            <>
              {overview.pickups.map((loan) => (
                <LoanRow key={loan.id} loan={loan} showMember {...rowProps} />
              ))}
              <MoreInLoans shown={overview.pickups.length} total={overview.totals.pickups} />
            </>
          )}
        </Stack>
        <Stack gap="sm">
          <Title order={4}>
            {t('circulation.overdue')} {overview && `(${overview.totals.overdue})`}
          </Title>
          {overview === null ? (
            <Loader size="sm" />
          ) : overview.overdue.length === 0 ? (
            <Text c="dimmed">{t('circulation.noOverdue')}</Text>
          ) : (
            <>
              {overview.overdue.map((loan) => (
                <LoanRow key={loan.id} loan={loan} showMember {...rowProps} />
              ))}
              <MoreInLoans shown={overview.overdue.length} total={overview.totals.overdue} />
            </>
          )}
        </Stack>
      </SimpleGrid>

      {check && (
        <CheckModal
          check={check}
          onClose={() => setCheck(null)}
          onDone={() => {
            setCheck(null)
            void refresh()
          }}
        />
      )}
    </Stack>
  )
}

function MemberSearch({
  onSelect,
}: {
  onSelect: (id: number) => void
}) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [scanning, setScanning] = useState(false)
  const [q] = useDebouncedValue(text.trim(), 300)
  const { data: results } = useApiData(
    () => (q.length >= 2 ? loansApi.findMembers(q) : Promise.resolve([])),
    `${q}`,
  )
  // A card number (typed, from a barcode reader or the camera) opens the member at once.
  function change(value: string) {
    setText(value)
    const digits = value.replace(/[\s-]/g, '')
    if (!/^\d{8}$/.test(digits)) return
    loansApi
      .findMembers(digits)
      .then((found) => {
        if (found.length === 1 && found[0].card_match) {
          onSelect(found[0].id)
          setText('')
        }
      })
      .catch(() => undefined)
  }

  return (
    <Card>
      <Stack gap="xs">
        <Group gap="xs" align="flex-end" wrap="nowrap">
          <TextInput
            style={{ flex: 1 }}
            label={t('circulation.findMember')}
            placeholder={t('circulation.findMemberPlaceholder')}
            leftSection={<SearchIcon />}
            value={text}
            onChange={(e) => change(e.currentTarget.value)}
          />
          <Button variant="outline" leftSection={<QrIcon />} onClick={() => setScanning(true)}>
            {t('card.scan')}
          </Button>
        </Group>
        <QrScanModal
          opened={scanning}
          onClose={() => setScanning(false)}
          onDetected={(code) => {
            setScanning(false)
            change(code)
          }}
        />
        {q.length >= 2 && results?.length === 0 && (
          <Text size="sm" c="dimmed">
            {t('circulation.noMember')}
          </Text>
        )}
        {results?.map((m) => (
          <UnstyledButton
            key={m.id}
            onClick={() => {
              onSelect(m.id)
              setText('')
            }}
            p="xs"
            style={{ borderRadius: 'var(--mantine-radius-md)', background: 'var(--hub-segment-bg)' }}
          >
            <Text fw={700} size="sm">
              {m.full_name}
            </Text>
            <Text size="xs" c="dimmed">
              CPF {formatCpf(m.cpf)}
            </Text>
          </UnstyledButton>
        ))}
      </Stack>
    </Card>
  )
}

function CopySearch({
  onFound,
}: {
  onFound: (copy: CopyLookup) => void
}) {
  const { t } = useTranslation()
  const [number, setNumber] = useState<number | string>('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function find() {
    if (!number) return
    setBusy(true)
    setError(null)
    try {
      onFound(await loansApi.findCopy(Number(number)))
      setNumber('')
    } catch {
      setError(t('circulation.copyNotFound'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <Stack gap="xs">
        <Group align="flex-end" wrap="nowrap">
          <NumberInput
            label={t('circulation.findCopy')}
            placeholder="000042"
            leftSection={<BarcodeIcon />}
            hideControls
            allowDecimal={false}
            allowNegative={false}
            value={number}
            onChange={setNumber}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void find()
            }}
            style={{ flex: 1 }}
          />
          <Button loading={busy} onClick={() => void find()}>
            {t('catalog.lookup')}
          </Button>
        </Group>
        {error && (
          <Text size="sm" c="red">
            {error}
          </Text>
        )}
      </Stack>
    </Card>
  )
}

/** The overview shows the most urgent ones; the Empréstimos page has every loan. */
function MoreInLoans({ shown, total }: { shown: number; total: number }) {
  const { t } = useTranslation()
  if (total <= shown) return null
  return (
    <Anchor component={Link} to="/staff/loans" size="sm">
      {t('circulation.moreInLoans', { count: total - shown })}
    </Anchor>
  )
}
