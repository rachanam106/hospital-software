export type Field = { key: string; label: string; type: 'text' | 'string' | 'number' | 'date' | 'choice'; options?: string[] }

export type SpecialtyConfig = {
  key: string
  label: string
  modules: string[]
  dashboard_widgets: string[]
  consultation_fields: Field[]
  investigation_types: string[]
}

export type Clinic = {
  id: number; name: string; specialty: string; specialty_label: string; address: string; phone: string
  email: string; registration_number: string; settings: Record<string, unknown>; setup_completed: boolean
}

export type Me = {
  id: number; username: string; first_name: string; last_name: string; email: string
  must_change_password: boolean; clinic: Clinic | null; roles: string[]; capabilities: string[]
  specialty_config: SpecialtyConfig | null; clinics: { id: number; name: string; roles: string[] }[]
}

export type Patient = {
  id: number; mrn: string; first_name: string; last_name: string; full_name: string; date_of_birth: string | null
  age: number | null; sex: string; phone: string; email: string; address: string; guardian_name: string
  emergency_contact: string; blood_group: string
}

export type Visit = {
  id: number; patient: number; patient_name: string; patient_mrn: string; doctor: number; doctor_name: string
  appointment: number | null; visit_type: string; status: string; visit_date: string; queue_number: number
  checked_in_at: string; has_consultation: boolean
}

export type Doctor = { id: number; name: string; roles: string[]; specialization: string }
