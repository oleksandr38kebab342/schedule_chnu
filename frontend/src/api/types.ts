/** Типи відповідей API (дзеркало Pydantic-схем бекенду). */

export type Parity = 'ODD' | 'EVEN' | 'BOTH'

export type LessonStatus =
  | 'NORMAL'
  | 'ADDED'
  | 'MOVED_IN'
  | 'MOVED_OUT'
  | 'SHIFTED'
  | 'REPLACED'
  | 'CANCELLED'

export type ExceptionAction = 'ADD' | 'MOVE' | 'CANCEL' | 'REPLACE'

export interface RoomView {
  id: number
  number: string
  building_code: string
  building_name: string
  floor: number | null
}

export interface TeacherView {
  id: number
  full_name: string
  short_name: string
  degree: string | null
  position: string | null
  is_substitute: boolean
}

export interface LessonView {
  entry_id: number
  /** Виняток, що породив це проведення (ADD, перенесення тощо); null — звичайна пара за шаблоном.
   *  Пара (entry_id, exception_id) унікальна в межах дня. */
  exception_id: number | null
  pair_number: number
  pair_label: string | null
  starts_at: string
  ends_at: string
  day_of_week: number
  week_parity: Parity
  subject_name: string
  subject_short: string | null
  lesson_type_code: string
  lesson_type_name: string
  lesson_type_short: string | null
  teachers: TeacherView[]
  rooms: RoomView[]
  groups: string[]
  subgroups: string[]
  streams: string[]
  note: string | null
  status: LessonStatus
  change_reason: string | null
  moved_to: string | null
  moved_from: string | null
}

export interface DayView {
  day: string
  day_of_week: number
  semester_id: number | null
  semester_name: string | null
  week_number: number | null
  parity: Parity | null
  is_working: boolean
  closed_reason: string | null
  lessons: LessonView[]
}

export interface WeekView {
  starts_on: string
  ends_on: string
  semester_id: number | null
  semester_name: string | null
  week_number: number | null
  parity: Parity | null
  days: DayView[]
}

export interface GroupOption {
  id: number
  name: string
  course: number | null
  department_id: number | null
  department_name: string | null
  faculty_id: number | null
  faculty_name: string | null
  faculty_short_name: string | null
}

export interface SubgroupOption {
  id: number
  group_id: number
  name: string
}

export interface TeacherOption {
  id: number
  full_name: string
  short_name: string
  degree: string | null
  position: string | null
  department_names: string[]
}

export interface RoomOption {
  id: number
  number: string
  building_id: number
  building_code: string
  building_name: string
  floor: number | null
  capacity: number | null
}

export interface LessonTypeOption {
  id: number
  code: string
  name: string
  short_name: string | null
}

export interface PairTimeOption {
  id: number
  number: number
  starts_at: string
  ends_at: string
  label: string | null
}

export interface CalendarInfo {
  day: string
  semester_id: number | null
  semester_name: string | null
  semester_start: string | null
  semester_end: string | null
  week_number: number | null
  parity: Parity | null
  week_starts_on: string | null
  week_ends_on: string | null
  is_working: boolean
  closed_reason: string | null
}

/** Призначення ролі: scope_type/scope_id — null для загального (всього університету). */
export interface RoleAssignment {
  role: string
  scope_type: 'faculty' | 'department' | null
  scope_id: number | null
}

export interface AssignmentRead extends RoleAssignment {
  role_name: string
  scope_name: string | null
}

export interface CurrentUser {
  id: number
  email: string
  full_name: string
  is_active: boolean
  roles: string[]
  permissions: string[]
  assignments: AssignmentRead[]
  /** Рівень найвищої ролі користувача: 100 — суперадмін, 80 — головний адмін, нижче — локальні. */
  level: number
}

/** Кількість записів, які буде видалено разом із факультетом або кафедрою. */
export interface DeleteImpact {
  departments: number
  groups: number
  subgroups: number
  teachers: number
  lessons: number
  /** Призначення ролей (адміністраторів), що будуть зняті разом із підрозділом. */
  role_assignments: number
}

export interface ScheduleEntry {
  id: number
  semester_id: number
  subject_id: number
  lesson_type_id: number
  pair_time_id: number
  day_of_week: number
  week_parity: Parity
  note: string | null
  teacher_ids: number[]
  room_ids: number[]
  group_ids: number[]
  subgroup_ids: number[]
  stream_ids: number[]
}

export interface ScheduleEntryPayload {
  semester_id: number
  subject_id: number
  lesson_type_id: number
  pair_time_id: number
  day_of_week: number
  week_parity: Parity
  note?: string | null
  teacher_ids: number[]
  room_ids: number[]
  group_ids: number[]
  subgroup_ids: number[]
  stream_ids: number[]
  override_reason?: string | null
}

export interface Conflict {
  kind: 'TEACHER' | 'ROOM' | 'GROUP' | 'SUBGROUP'
  severity: 'INFO' | 'WARNING' | 'ERROR'
  resource_id: number
  other_entry_id: number
  details: string
}

export interface ScheduleSaveResult {
  entry: ScheduleEntry | null
  conflicts: Conflict[]
  saved: boolean
  overridden: boolean
}

export interface ScheduleExceptionPayload {
  action: ExceptionAction
  on_date: string
  new_date?: string | null
  new_pair_time_id?: number | null
  new_room_id?: number | null
  new_teacher_id?: number | null
  reason?: string | null
}

export interface ScheduleException extends ScheduleExceptionPayload {
  id: number
  entry_id: number
}

export interface SubjectOption {
  id: number
  name: string
  code: string
  short_name: string | null
  is_active: boolean
}

export interface StreamOption {
  id: number
  name: string
  is_active: boolean
  group_ids: number[]
}

export interface SemesterOption {
  id: number
  academic_year_id: number
  ordinal: number
  name: string
  start_date: string
  end_date: string
  first_week_parity: Parity
}

export interface AuditRecord {
  id: number
  created_at: string
  user_id: number | null
  user_email: string | null
  action: string
  entity_type: string
  entity_id: number | null
  old_value: unknown
  new_value: unknown
  reason: string | null
}

/** Повний запис викладача для редагування в довідниках. */
export interface TeacherRecord {
  id: number
  first_name: string
  last_name: string
  middle_name: string | null
  short_name: string | null
  full_name: string
  degree: string | null
  position: string | null
  is_active: boolean
  department_ids: number[]
  primary_department_id: number | null
}

export interface TeacherPayload {
  first_name: string
  last_name: string
  middle_name?: string | null
  short_name?: string | null
  degree?: string | null
  position?: string | null
  department_ids?: number[]
  primary_department_id?: number | null
  is_active?: boolean
}

export interface DepartmentOption {
  id: number
  faculty_id: number
  name: string
  code: string
  short_name: string | null
  parent_id: number | null
  is_active: boolean
}

export interface FacultyRecord {
  id: number
  name: string
  code: string
  short_name: string | null
  is_active: boolean
}

/** Створення факультету: код задається лише тут, пізніше не змінюється. */
export interface FacultyCreatePayload {
  name: string
  code: string
  short_name?: string | null
}

export interface FacultyUpdatePayload {
  name?: string
  short_name?: string | null
  is_active?: boolean
}

export interface DepartmentPayload {
  faculty_id: number
  name: string
  code: string
  short_name?: string | null
  is_active?: boolean
}

export interface PairTimePayload {
  number: number
  starts_at: string
  ends_at: string
  label?: string | null
}

export interface RoleOption {
  code: string
  name: string
  level: number
  allowed_scopes: ('faculty' | 'department' | null)[]
  /** Чи може поточний користувач видати цю роль (з урахуванням рівня й області). */
  grantable: boolean
}

export interface UserRecord {
  id: number
  email: string
  full_name: string
  is_active: boolean
  roles: string[]
  role_names: string[]
  assignments: AssignmentRead[]
  /** Чи може поточний користувач редагувати/видаляти цей запис. */
  can_manage: boolean
}

export interface UserPayload {
  email?: string
  full_name: string
  password?: string
  is_active: boolean
  /** Повний набір призначень: на сервері замінює попередній. */
  assignments: RoleAssignment[]
}

export interface GroupRecord {
  id: number
  department_id: number
  name: string
  course: number | null
  students_count: number | null
  is_active: boolean
}

export interface GroupPayload {
  department_id: number
  name: string
  course?: number | null
  students_count?: number | null
  is_active?: boolean
}

export interface AcademicYearRecord {
  id: number
  name: string
  starts_on: string
  ends_on: string
}

export type WeekParity = 'ODD' | 'EVEN'

export type SemesterRecord = SemesterOption

export interface SemesterPayload {
  name?: string
  start_date?: string
  end_date?: string
  first_week_parity?: WeekParity
}

export interface SemesterCreatePayload {
  academic_year_id: number
  ordinal: 1 | 2
  name: string
  start_date: string
  end_date: string
  first_week_parity: WeekParity
}
