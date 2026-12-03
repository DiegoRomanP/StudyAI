import { useEffect, useRef } from "react";
import {
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api } from "../api/endpoints";
import { isInsufficientCreditsError, isNotFoundError, isPlanDocumentsUnavailableError } from "../api/errors";
import type {
  AssistantAskInput,
  AssistantHistoryDTO,
  AdaptivePlanOptions,
  DocumentDTO,
  LLMCredentialDTO,
  GoalCreate,
  GoalUpdate,
  LLMCredentialModelUpdate,
  LLMCredentialUpsert,
  LLMConnectionTest,
  LLMProviderKey,
  PlanDTO,
  QuizAnswer,
} from "../api/types";
import { adaptiveLearningKeys } from "./useAdaptiveLearning";
import { CREDITS_QUERY_KEY } from "./useCredits";

function replaceCachedLlmCredential(
  qc: ReturnType<typeof useQueryClient>,
  credential: LLMCredentialDTO,
) {
  const queryKey = ["llm-credentials"];
  if (!qc.getQueryData<LLMCredentialDTO[]>(queryKey)) {
    qc.invalidateQueries({ queryKey });
    return;
  }
  qc.setQueryData<LLMCredentialDTO[]>(queryKey, (credentials) => {
    if (!credentials) return credentials;
    const exists = credentials.some((item) => item.provider === credential.provider);
    return exists
      ? credentials.map((item) => (item.provider === credential.provider ? credential : item))
      : [...credentials, credential];
  });
}

function invalidateLlmRuntime(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ["llm-runtime"] });
}

function invalidateLlmCredentialsOnConflict(
  qc: ReturnType<typeof useQueryClient>,
  error: unknown,
) {
  const response = (error as { response?: { status?: number; data?: { code?: string } } })?.response;
  // 409: concurrent change; 404: another tab deleted the configuration.
  if (
    response?.status === 409 ||
    response?.status === 404 ||
    response?.data?.code === "LLM_AUTHENTICATION_FAILED"
  ) {
    qc.invalidateQueries({ queryKey: ["llm-credentials"] });
    invalidateLlmRuntime(qc);
  }
}

// --- Documents -------------------------------------------------------------
export const DOCUMENTS_QUERY_KEY = ["documents"] as const;

export interface DocumentListCache {
  documents: DocumentDTO[];
  source: "GET" | "POST";
  revision: number;
}

export function getDocumentsListSnapshot(queryClient: QueryClient) {
  const query = queryClient.getQueryState<DocumentListCache>(DOCUMENTS_QUERY_KEY);
  const cachedList = query?.data;

  return {
    documents: cachedList?.documents,
    isConfirmedByGet: query?.status === "success" && cachedList?.source === "GET",
  };
}

function mergeDocumentLists(
  fetchedDocuments: DocumentDTO[],
  newerDocuments: DocumentDTO[],
) {
  const documentsById = new Map(fetchedDocuments.map((document) => [document.id, document]));
  for (const document of newerDocuments) {
    documentsById.set(document.id, document);
  }
  return [...documentsById.values()];
}

export function useDocumentFigure(assetId: number) {
  return useQuery({
    queryKey: ["document-figure", assetId],
    queryFn: () => api.getDocumentFigure(assetId),
    staleTime: Infinity,
  });
}

export function useDocuments() {
  return useQuery({
    queryKey: DOCUMENTS_QUERY_KEY,
    queryFn: async ({ client }) => {
      const revisionAtFetchStart =
        client.getQueryData<DocumentListCache>(DOCUMENTS_QUERY_KEY)?.revision ?? 0;
      const documents = await api.listDocuments();
      const latestCache = client.getQueryData<DocumentListCache>(DOCUMENTS_QUERY_KEY);

      // Keep useful rows from a stale GET, but do not let it confirm the newer POST seed.
      if (latestCache && latestCache.revision !== revisionAtFetchStart) {
        return {
          ...latestCache,
          documents: mergeDocumentLists(documents, latestCache.documents),
        };
      }

      return { documents, source: "GET" as const, revision: revisionAtFetchStart };
    },
    select: (snapshot) => snapshot.documents,
    // While anything is still indexing, keep refreshing so the UI updates.
    refetchInterval: (query) =>
      (query.state.data?.documents ?? []).some((d) => d.status === "PENDING") ? 2000 : false,
  });
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => api.uploadDocument(file),
    onSuccess: (uploadedDocument) => {
      const cachedList = qc.getQueryData<DocumentListCache>(DOCUMENTS_QUERY_KEY);
      const documents = cachedList?.documents ?? [];
      const existingIndex = documents.findIndex(
        (document) => document.id === uploadedDocument.id,
      );
      const nextDocuments =
        existingIndex === -1
          ? [...documents, uploadedDocument]
          : documents.map((document) =>
              document.id === uploadedDocument.id ? uploadedDocument : document,
            );

      qc.setQueryData<DocumentListCache>(DOCUMENTS_QUERY_KEY, {
        documents: nextDocuments,
        source: "POST",
        revision: (cachedList?.revision ?? 0) + 1,
      });
      return qc.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY });
    },
  });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.deleteDocument(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY }),
  });
}

// --- Goals -----------------------------------------------------------------
export function useGoals() {
  return useQuery({ queryKey: ["goals"], queryFn: api.listGoals });
}

export function useCreateGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: GoalCreate) => api.createGoal(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
  });
}

export function useUpdateGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: GoalUpdate }) =>
      api.updateGoal(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
  });
}

export function useDeleteGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.deleteGoal(id),
    // A deleted goal keeps its plans and progress, so only the goal list changes.
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
  });
}

export function useArchiveGoal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, archive }: { id: number; archive: boolean }) =>
      archive ? api.archiveGoal(id) : api.unarchiveGoal(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["goals"] });
      // The active-goal count lives in the credit balance.
      void qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
    },
  });
}

// --- Plans -----------------------------------------------------------------
export function usePlans() {
  return useQuery({
    queryKey: ["plans"],
    queryFn: api.listPlans,
    refetchInterval: (query) =>
      (query.state.data ?? []).some((plan) => plan.status === "PROCESSING") ? 5000 : false,
  });
}

export function useGeneratePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      goalId,
      documentIds,
      idempotencyKey,
      pedagogy,
    }: {
      goalId: number;
      documentIds: number[];
      /** Reuse the same key when retrying the same logical request. */
      idempotencyKey?: string;
      pedagogy?: AdaptivePlanOptions;
    }) =>
      pedagogy
        ? api.generatePlan(goalId, documentIds, idempotencyKey, pedagogy)
        : api.generatePlan(goalId, documentIds, idempotencyKey),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
      return qc.invalidateQueries({ queryKey: ["plans"] });
    },
    // The server is the authority: a selection it rejects is stale, so re-read the list.
    onError: (error) => {
      // A 402 means the cached balance is stale.
      if (isInsufficientCreditsError(error)) void qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
      if (isPlanDocumentsUnavailableError(error)) {
        void qc.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY });
      }
    },
  });
}

export function useResumePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (planId: number) => api.resumePlan(planId),
    onSuccess: (status) => {
      // The cached plan turns PROCESSING again, so usePlan resumes its polling.
      qc.setQueryData<PlanDTO>(["plan", status.id], (current) => (current ? { ...current, ...status } : current));
      qc.invalidateQueries({ queryKey: ["plans"] });
      // Resuming may spend a free-AI use.
      qc.invalidateQueries({ queryKey: ["llm-runtime"] });
      qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
    },
    // A 409 means it was resumed or finished elsewhere: a FAILED plan is not polled, so reload it.
    onError: (_error, planId) => {
      qc.invalidateQueries({ queryKey: ["plan", planId] });
      qc.invalidateQueries({ queryKey: ["plans"] });
      qc.invalidateQueries({ queryKey: ["llm-runtime"] });
      qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
    },
  });
}

export function useDeletePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.deletePlan(id),
    onSuccess: (_, id) => {
      // Its sessions and quizzes no longer exist either: never reopen them from cache.
      const cachedSessions = [
        ...(qc.getQueryData<PlanDTO>(["plan", id])?.sessions ?? []),
        ...(qc.getQueryData<PlanDTO[]>(["plans"])?.find((plan) => plan.id === id)?.sessions ?? []),
      ];
      for (const session of cachedSessions) {
        qc.removeQueries({ queryKey: ["session", session.id] });
        qc.removeQueries({ queryKey: ["quiz", session.id] });
      }
      qc.removeQueries({ queryKey: ["plan", id] });
      qc.invalidateQueries({ queryKey: ["plans"] });
      // The plan's quiz results and flashcard reviews are deleted with it.
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

/** Fetch a plan and poll every 3s while it is still PROCESSING. */
export function usePlan(planId: number | null) {
  const qc = useQueryClient();
  const query = usePlanQuery(planId);
  // A plan that settles (READY) or fails (refund) changes the credit balance.
  const status = query.data?.status;
  const previous = useRef(status);
  useEffect(() => {
    if (previous.current === "PROCESSING" && status !== "PROCESSING") {
      void qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
      void qc.invalidateQueries({ queryKey: ["plans"] });
    }
    previous.current = status;
  }, [status, qc]);
  return query;
}

function usePlanQuery(planId: number | null) {
  return useQuery({
    queryKey: ["plan", planId],
    queryFn: () => api.getPlan(planId as number),
    enabled: planId != null,
    refetchInterval: (query) =>
      query.state.data?.status === "PROCESSING" && !isNotFoundError(query.state.error) ? 3000 : false,
  });
}

// --- Sessions & Quizzes ----------------------------------------------------
export function useSession(sessionId: number | null) {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => api.getSession(sessionId as number),
    enabled: sessionId != null,
    // The AI reinforcement runs in the background: follow it until it settles.
    refetchInterval: (current) => (current.state.data?.reinforcement_status === "PROCESSING" ? 3000 : false),
  });

  // When the reinforcement lands, its new quiz (and the plan's session list) must reload.
  const status = query.data?.reinforcement_status;
  const previous = useRef(status);
  useEffect(() => {
    if (previous.current === "PROCESSING" && status !== "PROCESSING") {
      void qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY });
    }
    if (previous.current === "PROCESSING" && status === "READY") {
      qc.invalidateQueries({ queryKey: ["quiz", sessionId] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      if (sessionId !== null) {
        qc.invalidateQueries({ queryKey: adaptiveLearningKeys.lesson(sessionId) });
        qc.invalidateQueries({ queryKey: adaptiveLearningKeys.assessment(sessionId) });
        qc.invalidateQueries({ queryKey: adaptiveLearningKeys.result(sessionId) });
      }
    }
    previous.current = status;
  }, [status, sessionId, qc]);

  return query;
}

export function useStartReinforcement() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: number) => api.startReinforcement(sessionId),
    onSuccess: (session) => qc.setQueryData(["session", session.id], session),
    onSettled: () => qc.invalidateQueries({ queryKey: CREDITS_QUERY_KEY }),
  });
}

export function useCancelReinforcement() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: number) => api.cancelReinforcement(sessionId),
    onSuccess: (session) => qc.setQueryData(["session", session.id], session),
  });
}

export function useQuiz(sessionId: number | null) {
  return useQuery({
    queryKey: ["quiz", sessionId],
    queryFn: () => api.getQuiz(sessionId as number),
    enabled: sessionId != null,
  });
}

/** The session's latest submitted test (404 while it has none). */
export function useSessionResult(sessionId: number | null) {
  return useQuery({
    queryKey: ["session-result", sessionId],
    queryFn: () => api.getSessionResult(sessionId as number),
    enabled: sessionId != null,
    retry: false,
  });
}

/** Read-only quizzes for several sessions (Práctica); shares the `["quiz", id]` cache. */
export function useSessionQuizzes(sessionIds: number[]) {
  return useQueries({
    queries: sessionIds.map((sessionId) => ({
      queryKey: ["quiz", sessionId],
      queryFn: () => api.getQuiz(sessionId),
    })),
  });
}

export function useSubmitQuiz() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      quizId,
      answers,
    }: {
      quizId: number;
      sessionId: number;
      answers: QuizAnswer[];
    }) => api.submitQuiz(quizId, answers),
    onSuccess: (_, { sessionId }) => {
      qc.invalidateQueries({ queryKey: ["session", sessionId] });
      qc.invalidateQueries({ queryKey: ["session-result", sessionId] });
      qc.invalidateQueries({ queryKey: ["plans"] });
      qc.invalidateQueries({ queryKey: ["plan"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

// --- Dashboard -------------------------------------------------------------
export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: api.getDashboard });
}

// --- LLM settings (bring-your-own-key) --------------------------------------
export function useProviderCatalog() {
  return useQuery({ queryKey: ["llm-provider-catalog"], queryFn: api.listProviderCatalog });
}

export function useLlmCredentials() {
  return useQuery({ queryKey: ["llm-credentials"], queryFn: api.listLlmCredentials });
}

export function useLlmRuntime() {
  return useQuery({ queryKey: ["llm-runtime"], queryFn: api.getLlmRuntime });
}

export function useSaveLlmCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, payload }: { provider: LLMProviderKey; payload: LLMCredentialUpsert }) =>
      api.saveLlmCredential(provider, payload),
    // The variables carry the plaintext key: never keep a finished save in the mutation cache.
    gcTime: 0,
    onSuccess: (credential) => {
      replaceCachedLlmCredential(qc, credential);
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

export function useUpdateLlmCredentialModel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      provider,
      payload,
    }: {
      provider: LLMProviderKey;
      payload: LLMCredentialModelUpdate;
    }) => api.updateLlmCredentialModel(provider, payload),
    onSuccess: (credential) => {
      replaceCachedLlmCredential(qc, credential);
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

export function useActivateLlmCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, expectedRevision }: { provider: LLMProviderKey; expectedRevision: number }) =>
      api.activateLlmCredential(provider, expectedRevision),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["llm-credentials"] });
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

export function useDeactivateAllLlmCredentials() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.deactivateAllLlmCredentials(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["llm-credentials"] });
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

export function useDeleteLlmCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (provider: LLMProviderKey) => api.deleteLlmCredential(provider),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["llm-credentials"] });
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

export function useTestLlmCredential() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, payload }: { provider: LLMProviderKey; payload: LLMConnectionTest }) =>
      api.testLlmCredential(provider, payload),
    onSuccess: ({ credential }) => {
      replaceCachedLlmCredential(qc, credential);
      invalidateLlmRuntime(qc);
    },
    onError: (error) => invalidateLlmCredentialsOnConflict(qc, error),
  });
}

/** Installed models for a provider whose catalog entry supports model discovery. */
export function useProviderModels(provider: LLMProviderKey, enabled: boolean) {
  return useQuery({
    queryKey: ["llm-provider-models", provider],
    queryFn: () => api.listProviderModels(provider),
    enabled,
    retry: false,
  });
}

/** The study assistant chat of one session. */
export function useAssistantHistory(sessionId: number | null) {
  return useQuery({
    queryKey: ["assistant", sessionId],
    queryFn: () => api.getAssistantHistory(sessionId as number),
    enabled: sessionId != null,
  });
}

export function useAskAssistant(sessionId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: AssistantAskInput) => api.askAssistant(sessionId, input),
    onSuccess: (reply) => {
      qc.setQueryData<AssistantHistoryDTO>(["assistant", sessionId], (current) => ({
        messages: [...(current?.messages ?? []), reply.question, reply.answer],
        remaining: reply.remaining,
      }));
      qc.invalidateQueries({ queryKey: ["assistant-questions"] });
    },
  });
}

/** Every question the learner asked the assistant (Mis preguntas). */
export function useAssistantQuestions(planId?: number) {
  return useQuery({
    queryKey: ["assistant-questions", planId ?? null],
    queryFn: () => api.listAssistantQuestions(planId),
  });
}
