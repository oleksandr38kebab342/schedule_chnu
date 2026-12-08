import { useRef, useState } from 'react'

import { adminApi } from '../api/endpoints'
import type { DeleteImpact, FacultyRecord } from '../api/types'
import { errorText } from '../lib/errors'
import { canManageFaculty, type ScopeInfo } from '../lib/scope'
import { DeleteImpactDialog } from './DeleteImpactDialog'
import { Dialog } from './Dialog'
import { EmptyState, ErrorAlert, Skeletons } from './Feedback'
import { Icon } from './Icon'

interface FacultiesPanelProps {
  faculties: FacultyRecord[]
  loading: boolean
  /** Область керування факультетами (право faculty.manage). */
  scope: ScopeInfo
  /** Глобальне право faculty.manage: створення й видалення факультетів. */
  isGlobal: boolean
  /** Викликається після збереження або видалення; батьківська сторінка перечитує дані. */
  onChanged: (message: string) => void
}

/** Список факультетів зі створенням, редагуванням і видаленням у межах права. */
export function FacultiesPanel({ faculties, loading, scope, isGlobal, onChanged }: FacultiesPanelProps) {
  const [editing, setEditing] = useState<FacultyRecord | 'new' | null>(null)
  const [deleting, setDeleting] = useState<FacultyRecord | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [impact, setImpact] = useState<DeleteImpact | null>(null)
  const [impactError, setImpactError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  /** Відповіді delete-impact для вже закритого вікна ігноруємо. */
  const impactRequest = useRef(0)

  const openDelete = (faculty: FacultyRecord) => {
    const id = impactRequest.current + 1
    impactRequest.current = id
    setDeleting(faculty)
    setImpact(null)
    setImpactError(null)
    adminApi
      .facultyDeleteImpact(faculty.id)
      .then((result) => {
        if (impactRequest.current === id) setImpact(result)
      })
      .catch((cause: unknown) => {
        if (impactRequest.current === id)
          setImpactError(errorText(cause, 'Не вдалося перевірити, що буде видалено'))
      })
  }

  const closeDelete = () => {
    impactRequest.current += 1
    setDeleting(null)
  }

  const removeFaculty = async () => {
    if (!deleting) return
    const name = deleting.name
    setDeleteBusy(true)
    setError(null)
    try {
      await adminApi.deleteFaculty(deleting.id)
      closeDelete()
      onChanged(`Факультет ${name} видалено`)
    } catch (cause) {
      closeDelete()
      setError(errorText(cause, 'Не вдалося видалити факультет'))
    } finally {
      setDeleteBusy(false)
    }
  }

  return (
    <section className="panel data__panel" aria-label="Факультети">
      <div className="data__toolbar">
        <span className="data__count">Усього факультетів: {faculties.length}</span>
        {isGlobal ? (
          <button
            type="button"
            className="btn btn--primary btn--sm"
            onClick={() => setEditing('new')}
          >
            <Icon name="plus" size={17} />
            Додати факультет
          </button>
        ) : null}
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      {loading ? (
        <Skeletons count={2} />
      ) : faculties.length === 0 ? (
        <EmptyState
          title="Факультетів ще немає"
          description={
            isGlobal
              ? 'Додайте перший факультет — він зʼявиться у формі кафедри.'
              : 'Факультети ще не додано адміністратором університету.'
          }
          icon="grid"
        />
      ) : (
        <ul className="person-list">
          {faculties.map((faculty) => (
            <li
              key={faculty.id}
              className={faculty.is_active ? 'person' : 'person person--inactive'}
            >
              <span className="person__avatar person__avatar--icon" aria-hidden="true">
                <Icon name="grid" size={19} />
              </span>
              <div className="person__body">
                <p className="person__name">{faculty.name}</p>
                <p className="person__meta">
                  {faculty.code}
                  {faculty.short_name ? ` · ${faculty.short_name}` : ''}
                </p>
              </div>
              <div className="person__side">
                {!faculty.is_active ? (
                  <span className="badge badge--muted">Неактивний</span>
                ) : null}
                {canManageFaculty(scope, faculty.id) ? (
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm"
                    aria-label={`Редагувати факультет ${faculty.name}`}
                    onClick={() => setEditing(faculty)}
                  >
                    <Icon name="edit" size={16} />
                    <span className="btn__text">Редагувати</span>
                  </button>
                ) : null}
                {isGlobal ? (
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm btn--danger-ghost"
                    aria-label={`Видалити факультет ${faculty.name}`}
                    onClick={() => openDelete(faculty)}
                  >
                    <Icon name="trash" size={16} />
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing !== null ? (
        <FacultyDialog
          faculty={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null)
            onChanged(message)
          }}
        />
      ) : null}

      {deleting ? (
        <DeleteImpactDialog
          title={`Видалити ${deleting.name}?`}
          description={`${deleting.code}. Видалення незворотне.`}
          impact={impact}
          loadError={impactError}
          busy={deleteBusy}
          onConfirm={removeFaculty}
          onClose={closeDelete}
        />
      ) : null}
    </section>
  )
}

interface FacultyDialogProps {
  faculty: FacultyRecord | null
  onClose: () => void
  onSaved: (message: string) => void
}

function FacultyDialog({ faculty, onClose, onSaved }: FacultyDialogProps) {
  const [form, setForm] = useState({
    name: faculty?.name ?? '',
    code: faculty?.code ?? '',
    short_name: faculty?.short_name ?? '',
    is_active: faculty?.is_active ?? true,
  })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const patch = (changes: Partial<typeof form>) =>
    setForm((previous) => ({ ...previous, ...changes }))

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.name.trim() || (!faculty && !form.code.trim())) {
      setError(faculty ? 'Заповніть назву факультету' : 'Заповніть назву та код факультету')
      return
    }
    setBusy(true)
    setError(null)
    const shortName = form.short_name.trim() || null
    try {
      if (faculty) {
        // Код на сервері не змінюється, тому в оновлення його не надсилаємо.
        await adminApi.updateFaculty(faculty.id, {
          name: form.name.trim(),
          short_name: shortName,
          is_active: form.is_active,
        })
        onSaved('Факультет оновлено')
      } else {
        await adminApi.createFaculty({
          name: form.name.trim(),
          code: form.code.trim(),
          short_name: shortName,
        })
        onSaved('Факультет додано')
      }
    } catch (cause) {
      setError(errorText(cause, 'Не вдалося зберегти факультет'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      title={faculty ? 'Редагування факультету' : 'Новий факультет'}
      description={
        faculty
          ? 'Код факультету не змінюється після створення.'
          : 'Факультет використовується у формі кафедри.'
      }
      onClose={onClose}
      size="md"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button type="submit" form="faculty-form" className="btn btn--primary" disabled={busy}>
            <Icon name="check" size={17} />
            {busy ? 'Зберігаємо…' : 'Зберегти'}
          </button>
        </>
      }
    >
      <form id="faculty-form" className="form" onSubmit={submit}>
        <label className="field" htmlFor="faculty-name">
          <span className="field__label">Назва</span>
          <input
            id="faculty-name"
            className="input"
            value={form.name}
            required
            placeholder="Факультет інформаційних технологій"
            onChange={(event) => patch({ name: event.target.value })}
          />
        </label>

        <div className="form__grid form__grid--two">
          <label className="field" htmlFor="faculty-code">
            <span className="field__label">Код</span>
            <input
              id="faculty-code"
              className="input"
              value={form.code}
              required={!faculty}
              disabled={faculty !== null}
              placeholder="FTKN"
              onChange={(event) => patch({ code: event.target.value })}
            />
          </label>
          <label className="field" htmlFor="faculty-short">
            <span className="field__label">Скорочена назва</span>
            <input
              id="faculty-short"
              className="input"
              value={form.short_name}
              placeholder="ФТКН"
              onChange={(event) => patch({ short_name: event.target.value })}
            />
          </label>
        </div>

        {faculty ? (
          <label className="data__checkbox" htmlFor="faculty-active">
            <input
              id="faculty-active"
              type="checkbox"
              checked={form.is_active}
              onChange={(event) => patch({ is_active: event.target.checked })}
            />
            Факультет активний
          </label>
        ) : null}

        {error ? (
          <div className="alert alert--danger" role="alert">
            <Icon name="alert" size={18} />
            <span className="alert__text">{error}</span>
          </div>
        ) : null}
      </form>
    </Dialog>
  )
}
