import { useMutation } from "@tanstack/react-query";

import { api } from "../api/endpoints";
import type { ComplaintCreate } from "../api/types";

export function useSubmitComplaint() {
  return useMutation({ mutationFn: (payload: ComplaintCreate) => api.submitComplaint(payload) });
}
