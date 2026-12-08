import { useMemo } from 'react'

import type { DepartmentOption, FacultyRecord, RoleOption } from '../api/types'
import {
  firstScopeValue,
  hasScopeValue,
  scopeGroupsFor,
  type AssignmentDraft,
  newDraftKey,
} from '../lib/assignments'
import { Icon } from './Icon'

interface AssignmentsEditorProps {
  drafts: AssignmentDraft[]
  /** Ролі, які можна призначити (вже відфільтровані за правами). */
  roles: RoleOption[]
  faculties: FacultyRecord[]
  departments: DepartmentOption[]
  /** Усі факультети для підписів кафедр, навіть якщо їх немає серед варіантів. */
  allFaculties?: FacultyRecord[]
  /** Чи пропонувати «Весь університет» (рівень користувача ≥ 80). */
  allowGlobal: boolean
  onChange: (drafts: AssignmentDraft[]) => void
  idPrefix?: string
}

/**
 * Редактор призначень: рядок = роль + область дії. Варіанти області залежать
 * від allowed_scopes ролі; кафедри згруповані за факультетом.
 */
export function AssignmentsEditor({
  drafts,
  roles,
  faculties,
  departments,
  allFaculties,
  allowGlobal,
  onChange,
  idPrefix = 'assignment',
}: AssignmentsEditorProps) {
  const roleByCode = useMemo(() => new Map(roles.map((role) => [role.code, role])), [roles])

  const update = (key: string, changes: Partial<AssignmentDraft>) =>
    onChange(drafts.map((draft) => (draft.key === key ? { ...draft, ...changes } : draft)))

  const changeRole = (key: string, role: string) => {
    const groups = scopeGroupsFor(roleByCode.get(role), {
      allowGlobal,
      faculties,
      departments,
      allFaculties,
    })
    const current = drafts.find((draft) => draft.key === key)?.scope ?? ''
    const scope = hasScopeValue(groups, current) ? current : firstScopeValue(groups)
    update(key, { role, scope })
  }

  const addRow = () => {
    const role = roles[0]?.code ?? ''
    const groups = scopeGroupsFor(roles[0], { allowGlobal, faculties, departments, allFaculties })
    onChange([...drafts, { key: newDraftKey(), role, scope: firstScopeValue(groups) }])
  }

  const removeRow = (key: string) => onChange(drafts.filter((draft) => draft.key !== key))

  return (
    <div className="assign-editor">
      <ul className="assign-list" aria-label="Призначення ролей">
        {drafts.map((draft, index) => {
          const groups = scopeGroupsFor(roleByCode.get(draft.role), {
            allowGlobal,
            faculties,
            departments,
            allFaculties,
          })
          const rowNumber = index + 1
          return (
            <li key={draft.key} className="assign-row">
              <select
                id={`${idPrefix}-role-${draft.key}`}
                className="select"
                aria-label={`Роль, призначення ${rowNumber}`}
                value={draft.role}
                onChange={(event) => changeRole(draft.key, event.target.value)}
              >
                {draft.role && !roleByCode.has(draft.role) ? (
                  <option value={draft.role}>{draft.role}</option>
                ) : null}
                {roles.map((role) => (
                  <option key={role.code} value={role.code}>
                    {role.name}
                  </option>
                ))}
              </select>

              <select
                id={`${idPrefix}-scope-${draft.key}`}
                className="select"
                aria-label={`Область дії, призначення ${rowNumber}`}
                value={draft.scope}
                disabled={groups.length === 0}
                onChange={(event) => update(draft.key, { scope: event.target.value })}
              >
                {groups.length === 0 ? <option value="">Немає доступних областей</option> : null}
                {groups.length > 0 && !hasScopeValue(groups, draft.scope) ? (
                  <option value="">Оберіть область</option>
                ) : null}
                {groups.map((group) =>
                  group.label === null ? (
                    group.options.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))
                  ) : (
                    <optgroup key={group.label} label={group.label}>
                      {group.options.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </optgroup>
                  ),
                )}
              </select>

              <button
                type="button"
                className="iconbtn iconbtn--sm"
                aria-label={`Прибрати призначення ${rowNumber}`}
                disabled={drafts.length <= 1}
                onClick={() => removeRow(draft.key)}
              >
                <Icon name="trash" size={16} />
              </button>
            </li>
          )
        })}
      </ul>

      <button
        type="button"
        className="btn btn--ghost btn--sm"
        onClick={addRow}
        disabled={roles.length === 0}
      >
        <Icon name="plus" size={16} />
        Додати роль
      </button>
    </div>
  )
}
