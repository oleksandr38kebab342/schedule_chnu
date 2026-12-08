import type { DeleteImpact } from '../api/types'
import { Dialog } from './Dialog'
import { Icon } from './Icon'
import { Skeletons } from './Feedback'

interface DeleteImpactDialogProps {
  title: string
  description?: string
  /** Результат delete-impact; null — ще вантажиться. */
  impact: DeleteImpact | null
  loadError: string | null
  busy: boolean
  onConfirm: () => void
  onClose: () => void
}

/**
 * Підтвердження видалення з показом наслідків: скільки кафедр, груп і підгруп
 * піде разом із записом і скільки викладачів відʼєднається. Якщо є заняття,
 * видалення неможливе — підтвердити не дамо.
 */
export function DeleteImpactDialog({
  title,
  description,
  impact,
  loadError,
  busy,
  onConfirm,
  onClose,
}: DeleteImpactDialogProps) {
  const blockedByLessons = impact !== null && impact.lessons > 0
  const canConfirm = impact !== null && loadError === null && !blockedByLessons && !busy

  return (
    <Dialog
      title={title}
      description={description}
      onClose={onClose}
      size="sm"
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Скасувати
          </button>
          <button
            type="button"
            className="btn btn--danger"
            onClick={onConfirm}
            disabled={!canConfirm}
          >
            <Icon name="trash" size={17} />
            {busy ? 'Видаляємо…' : 'Видалити'}
          </button>
        </>
      }
    >
      {loadError ? (
        <div className="alert alert--danger" role="alert">
          <Icon name="alert" size={18} />
          <span className="alert__text">{loadError}</span>
        </div>
      ) : impact === null ? (
        <Skeletons count={1} />
      ) : (
        <div className="stack">
          <p className="dialog__text">
            Буде видалено: {impact.departments} кафедр, {impact.groups} груп, {impact.subgroups}{' '}
            підгруп; відʼєднано викладачів: {impact.teachers}.
          </p>
          {impact.role_assignments > 0 && (
            <p className="dialog__text">
              Адміністратори втратять призначення на цей підрозділ: {impact.role_assignments}.
            </p>
          )}
          {blockedByLessons ? (
            <div className="alert alert--danger" role="alert">
              <Icon name="alert" size={18} />
              <span className="alert__text">
                Видалити неможливо: спершу видаліть або перенесіть {impact.lessons} занять.
              </span>
            </div>
          ) : null}
        </div>
      )}
    </Dialog>
  )
}
