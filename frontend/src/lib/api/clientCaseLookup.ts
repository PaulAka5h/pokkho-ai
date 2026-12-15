import type { components } from "./schema";

type CaseListResponse = components["schemas"]["CaseListResponse"];
type CaseMemberResponse = components["schemas"]["CaseMemberResponse"];

export function caseCountsByClientProfile(
  cases: CaseListResponse[],
  memberships: CaseMemberResponse[],
): Map<string, number> {
  const caseIds = new Set(cases.map((matter) => matter.id));
  const caseIdsByClient = new Map<string, Set<string>>();

  for (const member of memberships) {
    if (
      member.role !== "client" ||
      !member.client_profile_id ||
      !caseIds.has(member.case_id)
    ) {
      continue;
    }

    const assignedCases = caseIdsByClient.get(member.client_profile_id) ?? new Set<string>();
    assignedCases.add(member.case_id);
    caseIdsByClient.set(member.client_profile_id, assignedCases);
  }

  return new Map(
    [...caseIdsByClient].map(([clientId, assignedCases]) => [
      clientId,
      assignedCases.size,
    ]),
  );
}

export function casesForClientProfile(
  cases: CaseListResponse[],
  memberships: CaseMemberResponse[],
  clientProfileId: string,
): CaseListResponse[] {
  const caseIds = new Set(
    memberships
      .filter(
        (member) =>
          member.role === "client" &&
          member.client_profile_id === clientProfileId,
      )
      .map((member) => member.case_id),
  );
  return cases.filter((matter) => caseIds.has(matter.id));
}
