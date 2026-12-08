/** Виклики API, згруповані за призначенням. */

import { download, request } from './client'
import type {
  AcademicYearRecord,
  AuditRecord,
  CalendarInfo,
  CurrentUser,
  DayView,
  DeleteImpact,
  DepartmentOption,
  DepartmentPayload,
  FacultyCreatePayload,
  FacultyRecord,
  FacultyUpdatePayload,
  GroupOption,
  GroupPayload,
  GroupRecord,
  LessonTypeOption,
  PairTimeOption,
  PairTimePayload,
  RoleOption,
  RoomOption,
  ScheduleEntry,
  ScheduleException,
  ScheduleExceptionPayload,
  ScheduleEntryPayload,
  ScheduleSaveResult,
  SemesterCreatePayload,
  SemesterOption,
  SemesterPayload,
  SemesterRecord,
  StreamOption,
  SubgroupOption,
  SubjectOption,
  TeacherOption,
  TeacherPayload,
  TeacherRecord,
  UserPayload,
  UserRecord,
  WeekView,
} from './types'

export type ViewScope = 'day' | 'week'

/** Читання опублікованого розкладу — без входу. */
export const publicApi = {
  groups: (search?: string) => request<GroupOption[]>('/public/groups', { query: { search } }),
  subgroups: (groupId: number) =>
    request<SubgroupOption[]>(`/public/groups/${groupId}/subgroups`),
  teachers: (search?: string) =>
    request<TeacherOption[]>('/public/teachers', { query: { search } }),
  rooms: (search?: string) => request<RoomOption[]>('/public/rooms', { query: { search } }),
  lessonTypes: () => request<LessonTypeOption[]>('/public/lesson-types'),
  times: () => request<PairTimeOption[]>('/public/times'),
  calendar: (date?: string, semesterId?: number) =>
    request<CalendarInfo>('/public/calendar', { query: { date, semester_id: semesterId } }),

  groupDay: (groupId: number, date: string, subgroupId?: number | null) =>
    request<DayView>(`/public/schedule/group/${groupId}/day`, {
      query: { date, subgroup_id: subgroupId ?? undefined },
    }),
  groupWeek: (groupId: number, date: string, subgroupId?: number | null) =>
    request<WeekView>(`/public/schedule/group/${groupId}/week`, {
      query: { date, subgroup_id: subgroupId ?? undefined },
    }),
  teacherDay: (teacherId: number, date: string) =>
    request<DayView>(`/public/schedule/teacher/${teacherId}/day`, { query: { date } }),
  teacherWeek: (teacherId: number, date: string) =>
    request<WeekView>(`/public/schedule/teacher/${teacherId}/week`, { query: { date } }),
  roomDay: (roomId: number, date: string) =>
    request<DayView>(`/public/schedule/room/${roomId}/day`, { query: { date } }),
  roomWeek: (roomId: number, date: string) =>
    request<WeekView>(`/public/schedule/room/${roomId}/week`, { query: { date } }),
}

export const authApi = {
  login: (email: string, password: string) =>
    request<{ access_token: string; token_type: string }>('/auth/login', {
      method: 'POST',
      body: { email, password },
    }),
  me: () => request<CurrentUser>('/auth/me', { auth: true }),
}

/** Усе, що потребує входу й прав: редагування розкладу, експорт, аудит. */
export const adminApi = {
  semesters: () => request<SemesterOption[]>('/semesters', { auth: true }),
  subjects: () => request<SubjectOption[]>('/subjects', { auth: true }),
  streams: () => request<StreamOption[]>('/streams', { auth: true }),

  entry: (entryId: number) => request<ScheduleEntry>(`/schedule/${entryId}`, { auth: true }),
  entries: (semesterId: number) =>
    request<ScheduleEntry[]>('/schedule/entries', {
      query: { semester_id: semesterId },
      auth: true,
    }),
  createEntry: (payload: ScheduleEntryPayload) =>
    request<ScheduleSaveResult>('/schedule', { method: 'POST', body: payload, auth: true }),
  updateEntry: (entryId: number, payload: ScheduleEntryPayload) =>
    request<ScheduleSaveResult>(`/schedule/${entryId}`, {
      method: 'PUT',
      body: payload,
      auth: true,
    }),
  deleteEntry: (entryId: number) =>
    request<void>(`/schedule/${entryId}`, { method: 'DELETE', auth: true }),

  exceptions: (entryId: number) =>
    request<ScheduleException[]>(`/schedule/${entryId}/exceptions`, { auth: true }),
  createException: (entryId: number, payload: ScheduleExceptionPayload) =>
    request<ScheduleException>(`/schedule/${entryId}/exceptions`, {
      method: 'POST',
      body: payload,
      auth: true,
    }),
  deleteException: (exceptionId: number) =>
    request<void>(`/schedule/exceptions/${exceptionId}`, { method: 'DELETE', auth: true }),

  exportGroups: (semesterId: number, groupIds: number[]) =>
    download('/export', { semester_id: semesterId, group_ids: groupIds }),

  audit: (limit = 100) => request<AuditRecord[]>('/audit', { query: { limit }, auth: true }),

  // Довідники: викладачі, кафедри, розклад дзвінків.
  teachers: () => request<TeacherRecord[]>('/teachers', { auth: true }),
  departments: () => request<DepartmentOption[]>('/departments', { auth: true }),
  faculties: () => request<FacultyRecord[]>('/faculties', { auth: true }),
  createDepartment: (payload: DepartmentPayload) =>
    request<DepartmentOption>('/departments', { method: 'POST', body: payload, auth: true }),
  updateDepartment: (departmentId: number, payload: Partial<DepartmentPayload>) =>
    request<DepartmentOption>(`/departments/${departmentId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
    }),
  departmentDeleteImpact: (departmentId: number) =>
    request<DeleteImpact>(`/departments/${departmentId}/delete-impact`, { auth: true }),
  deleteDepartment: (departmentId: number) =>
    request<void>(`/departments/${departmentId}`, { method: 'DELETE', auth: true }),
  createFaculty: (payload: FacultyCreatePayload) =>
    request<FacultyRecord>('/faculties', { method: 'POST', body: payload, auth: true }),
  updateFaculty: (facultyId: number, payload: FacultyUpdatePayload) =>
    request<FacultyRecord>(`/faculties/${facultyId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
    }),
  facultyDeleteImpact: (facultyId: number) =>
    request<DeleteImpact>(`/faculties/${facultyId}/delete-impact`, { auth: true }),
  /** Факультет із кафедрами й групами видаляється лише з confirm=true. */
  deleteFaculty: (facultyId: number) =>
    request<void>(`/faculties/${facultyId}`, {
      method: 'DELETE',
      query: { confirm: true },
      auth: true,
    }),
  createTeacher: (payload: TeacherPayload) =>
    request<TeacherRecord>('/teachers', { method: 'POST', body: payload, auth: true }),
  updateTeacher: (teacherId: number, payload: Partial<TeacherPayload>) =>
    request<TeacherRecord>(`/teachers/${teacherId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
    }),
  deleteTeacher: (teacherId: number) =>
    request<void>(`/teachers/${teacherId}`, { method: 'DELETE', auth: true }),
  times: () => request<PairTimeOption[]>('/times', { auth: true }),
  createTime: (payload: PairTimePayload) =>
    request<PairTimeOption>('/times', { method: 'POST', body: payload, auth: true }),
  updateTime: (timeId: number, payload: Omit<PairTimePayload, 'number'>) =>
    request<PairTimeOption>(`/times/${timeId}`, { method: 'PATCH', body: payload, auth: true }),

  // Користувачі та ролі.
  roles: () => request<RoleOption[]>('/roles', { auth: true }),
  users: () => request<UserRecord[]>('/users', { auth: true }),
  createUser: (payload: UserPayload) =>
    request<UserRecord>('/users', { method: 'POST', body: payload, auth: true }),
  updateUser: (userId: number, payload: Partial<UserPayload>) =>
    request<UserRecord>(`/users/${userId}`, { method: 'PATCH', body: payload, auth: true }),
  deleteUser: (userId: number) =>
    request<void>(`/users/${userId}`, { method: 'DELETE', auth: true }),

  // Групи.
  groups: () => request<GroupRecord[]>('/groups', { auth: true }),
  createGroup: (payload: GroupPayload) =>
    request<GroupRecord>('/groups', { method: 'POST', body: payload, auth: true }),
  updateGroup: (groupId: number, payload: Partial<GroupPayload>) =>
    request<GroupRecord>(`/groups/${groupId}`, { method: 'PATCH', body: payload, auth: true }),
  deleteGroup: (groupId: number) =>
    request<void>(`/groups/${groupId}`, { method: 'DELETE', auth: true }),

  // Семестри й навчальні роки.
  academicYears: () => request<AcademicYearRecord[]>('/academic-years', { auth: true }),
  createSemester: (payload: SemesterCreatePayload) =>
    request<SemesterRecord>('/semesters', { method: 'POST', body: payload, auth: true }),
  updateSemester: (semesterId: number, payload: SemesterPayload) =>
    request<SemesterRecord>(`/semesters/${semesterId}`, {
      method: 'PATCH',
      body: payload,
      auth: true,
    }),
}
