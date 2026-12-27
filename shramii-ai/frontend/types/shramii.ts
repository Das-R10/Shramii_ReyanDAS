export interface SystemHealth {
  status: string;
  demo_mode: boolean;
  llm_configured: boolean;
  llm_model: string;
  sql_database: {
    backend: string;
    is_postgresql: boolean;
    warning: string | null;
  };
  mongodb: {
    backend: string;
    is_real_mongodb: boolean;
    database: string;
    warning: string | null;
  };
  langsmith: {
    langsmith_configured: boolean;
    tracing_v2: boolean;
    project: string;
    mode: string;
    message: string;
  };
}

export interface OverviewResponse {
  kpis: {
    total_appointments: number;
    total_technicians: number;
    waiting_list_customers: number;
    waiting_list_total: number;
    waiting_list_allocated: number;
    calls_completed: number;
    confirmed_appointments: number;
    cancelled_appointments: number;
    rescheduled_appointments: number;
    unanswered_calls: number;
    human_handoffs: number;
    human_handoffs_total: number;
    urgent_cases: number;
    do_not_call_count: number;
  };
  call_outcome_distribution: Array<{ outcome: string; count: number }>;
  appointment_status_distribution: Array<{ status: string; count: number }>;
  technician_workload: Array<{
    technician_id: string;
    name: string;
    assigned: number;
    capacity: number;
    available: number;
  }>;
  system_status: SystemHealth;
}

export interface CustomerItem {
  id: string;
  name: string;
  phone: string;
  address: string;
  landmark: string;
  preferred_language: string;
  do_not_call: boolean;
  latest_visit_id: string | null;
  latest_visit_status: string | null;
  appliance_type: string | null;
}

export interface AppointmentItem {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string;
  appliance_type: string;
  problem_description: string;
  address_landmark: string;
  visit_date: string;
  slot_start: string | null;
  slot_end: string | null;
  time_slot: string;
  technician_id: string | null;
  technician_name: string;
  status: string;
  urgency: string;
  language: string;
  retry_count: number;
  do_not_call: boolean;
  notes: string | null;
}

export interface TechnicianScheduleColumn {
  technician_id: string;
  name: string;
  phone: string;
  skills: string[];
  service_areas: string[];
  max_daily_workload: number;
  current_workload: number;
  booked_slots: string[];
  free_slots: string[];
  assigned_appointments: Array<{
    visit_id: string;
    customer_id: string;
    customer_name: string;
    customer_landmark: string;
    appliance_type: string;
    problem_description: string;
    slot: string;
    visit_status: string;
    urgency: string;
  }>;
  cancelled_slots: Array<{
    visit_id: string;
    customer_id: string;
    customer_name: string;
    slot: string;
    appliance_type: string;
    status: string;
  }>;
}

export interface WaitingListItem {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string;
  appliance_type: string;
  problem_description: string;
  address_landmark: string;
  preferred_date: string;
  preferred_time: string;
  priority: number;
  status: string;
  allocated_visit_id: string | null;
  allocated_technician_id: string | null;
  allocated_technician_name: string | null;
  allocation_reason: string | null;
}

export interface HandoffItem {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string;
  visit_id: string | null;
  call_id: string | null;
  thread_id: string | null;
  reason: string;
  urgency: string;
  transcript: string;
  extracted_details: Record<string, unknown>;
  agent_recommendation: string;
  suggested_slot: string | null;
  suggested_technician_id: string | null;
  status: string;
  operator_notes: string | null;
  resolved_at: string | null;
  created_at: string | null;
}

export interface WorkflowEvent {
  step: number;
  node: string;
  status: string;
  timestamp: string;
  duration_ms?: number | null;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  route_taken: string | null;
}

export interface AgentRunResult {
  thread_id: string;
  interrupted: boolean;
  next_nodes: string[];
  customer_info: Record<string, unknown>;
  appointment_info: Record<string, unknown> | null;
  call_response: Record<string, unknown>;
  extracted_details: Record<string, unknown>;
  conversation_history: Array<{ speaker: string; text: string }>;
  agent_output: string;
  scheduling_decision: Record<string, unknown>;
  human_handoff: Record<string, unknown>;
  waiting_list_result: Record<string, unknown>;
  persistence_result: Record<string, unknown>;
  execution_events: WorkflowEvent[];
  execution_status: string;
}

export interface TestCaseResult {
  case_id: number;
  name: string;
  customer_behaviour: string;
  expected_result: string;
  input: Record<string, unknown>;
  agent_response: string;
  extracted_data: Record<string, unknown>;
  final_decision: Record<string, unknown>;
  human_handoff: boolean;
  handoff_details: Record<string, unknown>;
  execution_events: WorkflowEvent[];
  status: "PASS" | "FAIL";
  passed: boolean;
}
