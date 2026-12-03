// Shared API types mirroring the backend Pydantic schemas.

export type DocumentStatus = "PENDING" | "INDEXED" | "FAILED";
export type GoalType = "EXAM" | "LEARNING" | "MEMORIZATION";
export type AcademicProfileHint =
  | "auto"
  | "logical_deductive"
  | "critical_argumentative"
  | "linguistic_interpretive"
  | "systemic_empirical"
  | "applied_practical";
export interface AdaptivePlanOptions {
  content_version: 2;
  profile_hint?: AcademicProfileHint;
}
export type PlanStatus = "PROCESSING" | "READY" | "FAILED";
export type QuestionType = "FLASHCARD" | "MULTIPLE_CHOICE";

export interface DocumentDTO {
  id: number;
  filename: string;
  file_type: string;
  file_size: number;
  status: DocumentStatus;
  error_message: string;
  created_at: string;
}

export interface GoalDTO {
  id: number;
  goal_type: GoalType;
  title: string;
  description: string;
  exam_date?: string | null;
  created_at: string;
  /** Set when the goal is archived (no longer counts as active). */
  archived_at?: string | null;
}

export interface GoalCreate {
  goal_type: GoalType;
  title: string;
  description: string;
  exam_date?: string | null;
}

export interface GoalUpdate {
  goal_type?: GoalType;
  title?: string;
  description?: string;
  exam_date?: string | null;
}

export type SessionKind = "NEW" | "REVIEW";
export type ReinforcementStatus = "NONE" | "PROCESSING" | "READY" | "FAILED";
export type MasteryState = "SIN_DATOS" | "REFORZAR" | "EN_PROGRESO" | "DOMINADO";

export interface ReviewPoint {
  prompt: string;
  answer: string;
}

export interface PlanTopicDTO {
  id: number;
  name: string;
  subtopics: string[];
  difficulty: number;
  relevance: number;
  selected: boolean;
  mastery: number | null;
  review_box: number;
  mastery_state: MasteryState;
  priority: number;
}

export type SessionStatus = "PENDING" | "COMPLETED";

export interface SessionSummaryDTO {
  id: number;
  order_index: number;
  topic_name: string;
  duration_minutes: number;
  review_offset_days: number;
  status: SessionStatus;
  kind: SessionKind;
  topic_id: number | null;
  /** `YYYY-MM-DD`; null on sessions created before the adaptive route. */
  scheduled_date: string | null;
  reinforcement_status: ReinforcementStatus;
  content_ready?: boolean;
  /** Latest submitted test; null when the test was never sent. Only in `PlanDTO.sessions`. */
  last_result?: LastResultSummaryDTO | null;
}

export interface LastResultSummaryDTO {
  score: number;
  correct: number;
  /** Multiple-choice questions answered; 0 when the test only had flashcards. */
  total: number;
  /** Naive UTC; parse with `parseApiDate`. */
  created_at: string;
}

export type GenerationStage = "TOPICS" | "SESSIONS" | "CONTENT";

export interface PlanStatusDTO {
  id: number;
  status: PlanStatus;
  error_message: string;
  progress_stage?: GenerationStage | null;
  progress_done?: number;
  progress_total?: number;
}

export interface PlanDTO {
  id: number;
  title: string;
  status: PlanStatus;
  goal_id: number;
  document_ids: number[];
  created_at: string;
  error_message: string;
  progress_stage?: GenerationStage | null;
  progress_done?: number;
  progress_total?: number;
  topics: PlanTopicDTO[];
  sessions: SessionSummaryDTO[];
}

export interface SessionMaterialDTO {
  content_markdown: string;
  youtube_keywords: string[];
}

export interface SessionDetailDTO {
  id: number;
  plan_id: number;
  order_index: number;
  topic_name: string;
  duration_minutes: number;
  review_offset_days: number;
  status: SessionStatus;
  completed_at: string | null;
  material: SessionMaterialDTO | null;
  kind: SessionKind;
  topic_id: number | null;
  scheduled_date: string | null;
  review_points: ReviewPoint[];
  content_ready?: boolean;
  reinforcement_status: ReinforcementStatus;
  reinforcement_error: string;
}

export interface QuizQuestionDTO {
  id: number;
  order_index: number;
  question_type: QuestionType;
  prompt: string;
  options: string[];
  answer: string;
}

export interface QuizDTO {
  id: number;
  session_id: number;
  questions: QuizQuestionDTO[];
}

export interface QuizAnswer {
  question_id: number;
  selected_option?: string | null;
  quality?: number | null;
}

export type QuizResultDetail =
  | { type: "multiple_choice"; correct: boolean; selected: string | null; expected: string }
  | { type: "flashcard"; quality: number };

export interface QuizResultDTO {
  /** Percentage of correct multiple-choice answers; meaningless when `total` is 0. */
  score: number;
  correct: number;
  /** Multiple-choice questions answered; flashcards are rated for SM-2, not graded. */
  total: number;
  detail: Record<string, QuizResultDetail>;
}

export interface DashboardDTO {
  scores: { session_id: number; topic_name: string; score: number; completed_at: string | null }[];
  weak_topics: { topic_name: string; score: number }[];
  upcoming_reviews: { next_review_date: string; count: number }[];
  sessions_completed: number;
  average_score: number;
}

// --- LLM settings (bring-your-own-key) -------------------------------------

export type LLMProviderKey =
  | "ANTHROPIC"
  | "OPENAI"
  | "DEEPSEEK"
  | "OPENROUTER"
  | "NVIDIA"
  | "OLLAMA"
  | "GEMINI"
  | "CLAUDE_CODE"
  | "OPENCODE"
  | "PI"
  | "CODEX";

export interface ModelOption {
  id: string;
  free: boolean;
}

export interface ProviderCatalogEntry {
  provider: LLMProviderKey;
  label: string;
  requires_model_selection: boolean;
  default_model: string;
  default_base_url: string | null;
  // Always ordered free models first, then cheapest-to-priciest.
  common_models: ModelOption[];
  key_placeholder: string;
  requires_api_key: boolean;
  supports_model_discovery: boolean;
  supports_custom_base_url: boolean;
  allows_custom_model: boolean;
  // Agent CLIs only (Claude Code, OpenCode, Pi, Codex): whether the server has the binary.
  installed?: boolean | null;
}

export interface LLMCredentialDTO {
  provider: LLMProviderKey;
  label: string;
  masked_api_key: string;
  model: string;
  base_url: string;
  is_active: boolean;
  config_revision: number;
  is_verified: boolean;
  verified_at: string | null;
  requires_model_selection: boolean;
  requires_api_key: boolean;
  supports_model_discovery: boolean;
  supports_custom_base_url: boolean;
  allows_custom_model: boolean;
  created_at: string;
}

export interface LLMCredentialUpsert {
  api_key?: string;
  base_url?: string;
}

export interface LLMCredentialModelUpdate {
  model: string;
  base_url?: string | null;
  expected_revision: number;
}

export interface LLMConnectionTest {
  expected_revision: number;
}

export interface LLMConnectionTestResponse {
  ok: boolean;
  credential: LLMCredentialDTO;
}

export type LLMRuntimeSource = "USER" | "ENV" | "MOCK" | "UNAVAILABLE";

export interface AppConfigDTO {
  deployment_mode: "self_hosted" | "saas";
  auth_mode: "demo" | "supabase";
  billing_enabled?: boolean;
  signup_bonus_credits?: number;
}

export interface LLMRuntimeModels {
  topic_analysis: string;
  session_plan: string;
  session_content: string;
}

export interface LLMRuntimeDTO {
  source: LLMRuntimeSource;
  provider: LLMProviderKey | null;
  models: LLMRuntimeModels;
  fallback_reason: string | null;
  /** The server's included free-tier AI answers; the learner chose nothing. */
  bundled?: boolean;
  /** Today's allowance of the included AI; present while the server offers it. */
  free_ai?: FreeAiDTO | null;
}

export interface FreeAiDTO {
  limit: number;
  used: number;
  remaining: number;
}

export type LLMProviderErrorCode =
  | "LLM_ACCESS_DENIED"
  | "LLM_ASYNC_RESULT_UNAVAILABLE"
  | "LLM_AUTHENTICATION_FAILED"
  | "LLM_CONNECTION_FAILED"
  | "LLM_ENDPOINT_OR_MODEL_UNAVAILABLE"
  | "LLM_INVALID_RESPONSE"
  | "LLM_MODEL_UNAVAILABLE"
  | "LLM_OUTPUT_LIMIT"
  | "LLM_PROVIDER_ERROR"
  | "LLM_PROVIDER_UNAVAILABLE"
  | "LLM_QUOTA_EXHAUSTED"
  | "LLM_RATE_LIMITED"
  | "LLM_REFUSED"
  | "LLM_TIMEOUT"
  | "LLM_UNSUPPORTED_CONFIGURATION"
  | "LLM_UNSUPPORTED_REQUEST";

export interface LLMProviderErrorDTO {
  detail: string;
  code: LLMProviderErrorCode;
  provider: LLMProviderKey | null;
  upstream_status: number | null;
  retryable: boolean;
  retry_after_seconds: number | null;
}

export interface OllamaModel {
  id: string;
  size_bytes: number | null;
  parameter_size: string | null;
  context_length: number | null;
  free?: boolean;
}

// Study assistant
export type AssistantMode = "STUDY" | "EXAM";

export interface AssistantMessageDTO {
  id: number;
  role: "USER" | "ASSISTANT";
  mode: AssistantMode;
  content: string;
  created_at: string;
}

export interface AssistantHistoryDTO {
  messages: AssistantMessageDTO[];
  /** Free-AI messages left today; null with the learner's own AI. */
  remaining: number | null;
}

export interface AssistantAskInput {
  message: string;
  mode: AssistantMode;
  question_id?: string | null;
}

export interface AssistantAskDTO {
  question: AssistantMessageDTO;
  answer: AssistantMessageDTO;
  remaining: number | null;
}

export interface AssistantQuestionDTO {
  id: number;
  plan_id: number;
  plan_title: string;
  session_id: number;
  topic_name: string;
  mode: AssistantMode;
  question: string;
  answer: string;
  created_at: string;
}

// Credits and account (saas)
export type CreditTier = "free" | "credits" | "pass";
export type CreditReason =
  | "signup_bonus"
  | "purchase"
  | "pass_grant"
  | "plan"
  | "reinforcement"
  | "refund"
  | "admin_adjustment"
  | "expiration";
export type CreditSource = "purchased" | "pass";

export interface CreditBalanceDTO {
  purchased: number;
  pass_credits: number;
  pass_expires_at: string | null;
  /** Spendable now: purchased + valid pass credits. */
  total: number;
  tier: CreditTier;
  /** null = unlimited (always null in self-hosted). */
  max_documents: number | null;
  max_active_goals: number | null;
  documents_used: number;
  active_goals_used: number;
}

export interface CreditLedgerEntryDTO {
  id: number;
  delta: number;
  reason: CreditReason;
  source: CreditSource;
  reference_type: "plan" | "session" | "order" | null;
  reference_id: number | null;
  balance_after: number;
  created_at: string;
}

/** Stable `code` values of the saas-only errors (402 / 403) and of auth (401 / 409). */
export type CreditErrorCode = "INSUFFICIENT_CREDITS" | "PLAN_LIMIT_REACHED";
export type AuthErrorCode = "AUTH_REQUIRED" | "AUTH_INVALID_TOKEN" | "AUTH_EMAIL_CONFLICT";

// Billing (saas)
export interface ProductDTO {
  code: string;
  name: string;
  kind: "pack" | "pass";
  credits: number;
  pass_days: number | null;
  price_cents: number;
  currency: "PEN";
}

export interface CheckoutDTO {
  order_id: number;
  checkout_url: string;
}

export type OrderStatus = "pending" | "paid" | "failed" | "refunded";

export interface OrderDTO {
  id: number;
  product_code: string;
  status: OrderStatus;
  amount_cents: number;
  currency: string;
  created_at: string;
  paid_at: string | null;
}

// Libro de Reclamaciones (public)
export interface ComplaintCreate {
  name: string;
  document_id: string;
  address: string;
  phone: string;
  email: string;
  kind: "reclamo" | "queja";
  amount_cents: number | null;
  detail: string;
  request: string;
}

export interface AccountProfileDTO {
  id: number;
  email: string;
  is_admin: boolean;
  created_at: string;
}

export interface ComplaintReceiptDTO {
  code: string;
  created_at: string;
}

// Admin (requires is_admin in DB)
export type PaymentGatewayName = "mercadopago" | "culqi" | "fake";

export interface AdminOverviewUsersDTO {
  total: number;
  new: number;
  verified: number;
  active_pass: number;
  paid_users: number;
}

export interface AdminOverviewPlansDTO {
  total: number;
  processing: number;
  ready: number;
  failed: number;
  failure_rate: number;
}

export interface AdminOverviewLLMModelRowDTO {
  provider: string;
  model: string;
  calls: number;
  failed_calls: number;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  cost_usd: number;
}

export interface AdminOverviewDailyPointDTO {
  date: string;
  calls: number;
  failed_calls: number;
  cost_usd: number;
  new_users: number;
  plans_created: number;
}

export interface AdminOverviewLLMDTO {
  calls: number;
  failed_calls: number;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  cost_usd: number;
  avg_cost_per_plan_usd: number;
  avg_cost_per_reinforcement_usd: number;
  by_model: AdminOverviewLLMModelRowDTO[];
  daily: AdminOverviewDailyPointDTO[];
}

export interface AdminOverviewCreditsDTO {
  total_purchased_balance: number;
  total_pass_balance: number;
  granted_in_period: number;
  spent_in_period: number;
  admin_adjusted_in_period: number;
}

export interface AdminOverviewOrdersDTO {
  paid_count: number;
  pending_count: number;
  failed_count: number;
  revenue_cents: number;
  currency: string;
}

export interface AdminOverviewDTO {
  days: number;
  users: AdminOverviewUsersDTO;
  plans: AdminOverviewPlansDTO;
  llm_usage: AdminOverviewLLMDTO;
  credits: AdminOverviewCreditsDTO;
  orders: AdminOverviewOrdersDTO;
}

export interface AdminUserRowDTO {
  id: number;
  email: string;
  is_admin: boolean;
  email_verified_at: string | null;
  created_at: string;
  credit_balance: number;
  pass_credits: number;
  pass_expires_at: string | null;
  tier: CreditTier;
  plans_ready: number;
  plans_failed: number;
  llm_cost_usd: number;
  paid_orders_count: number;
  total_spent_cents: number;
}

export interface AdminUsersPageDTO {
  items: AdminUserRowDTO[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminCreditLedgerEntryDTO {
  id: number;
  delta: number;
  reason: CreditReason;
  source: CreditSource;
  reference_type: "plan" | "session" | "order" | null;
  reference_id: number | null;
  balance_after: number;
  actor_user_id: number | null;
  note: string | null;
  created_at: string;
}

export interface AdminUserOrderSummaryDTO {
  id: number;
  product_code: string;
  status: OrderStatus;
  amount_cents: number;
  currency: string;
  gateway: PaymentGatewayName;
  created_at: string;
  paid_at: string | null;
}

export interface AdminUserPlanSummaryDTO {
  id: number;
  title: string;
  status: PlanStatus;
  created_at: string;
}

export interface AdminUserLLMTotalsDTO {
  calls: number;
  failed_calls: number;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  cost_usd: number;
}

export interface AdminUserDetailDTO {
  user: AdminUserRowDTO;
  ledger: AdminCreditLedgerEntryDTO[];
  orders: AdminUserOrderSummaryDTO[];
  plans: AdminUserPlanSummaryDTO[];
  llm_totals: AdminUserLLMTotalsDTO;
}

export interface AdminCreditAdjustRequest {
  delta: number;
  note: string;
  idempotency_key: string;
}

export interface AdminCreditAdjustResponse {
  ledger_entry: AdminCreditLedgerEntryDTO;
  credit_balance: number;
  pass_credits: number;
  total_credits: number;
}
