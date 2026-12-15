import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cases.schemas import (
    AuditLogResponse,
    CaseAccess,
    CaseCreate,
    CaseListResponse,
    CaseMemberCreate,
    CaseMemberResponse,
    InvitationCreate,
    InvitationResponse,
    CasePatch,
    CaseResponse,
)
from app.tenancy import resolve_actor_organization

_CASE_FIELDS = """
    c.id, c.organization_id, c.reference_no, c.title, c.case_type,
    c.workflow_template_id, c.court, c.court_case_no, c.jurisdiction,
    c.opposing_party, c.description, c.internal_notes, c.client_objectives,
    c.status, c.current_stage, c.key_dates, c.closed_at, c.closed_by,
    c.retention_until, c.created_by, c.created_at, c.updated_at,
    c.archived_at, c.archived_by,
    (SELECT count(*) FROM public.hearings h WHERE h.case_id = c.id) AS hearing_count,
    (SELECT count(*) FROM public.hearings h
     WHERE h.case_id = c.id AND h.date_status = 'held') AS hearings_held
"""
DEFAULT_CASE_STAGES = (
    ("Case intake", "Case intake"),
    ("Document review", "Document review"),
    ("Legal research", "Legal research"),
    ("Strategy preparation", "Strategy preparation"),
    ("Hearings", "Hearings"),
    ("Resolution", "Resolution"),
)


async def list_cases(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    include_archived: bool = False,
    client_profile_id: UUID | None = None,
) -> list[CaseListResponse]:
    client_filter = ""
    params: dict[str, object] = {
        "acting_user_id": acting_user_id,
        "include_archived": include_archived,
    }
    if client_profile_id is not None:
        client_filter = """
              AND EXISTS (
                SELECT 1 FROM public.case_members AS client_member
                WHERE client_member.case_id = c.id
                  AND client_member.client_profile_id = :client_profile_id
                  AND client_member.role = 'client'
                  AND client_member.status != 'revoked')
        """
        params["client_profile_id"] = client_profile_id

    result = await session.execute(
        text(
            f"""
            SELECT {_CASE_FIELDS},
                   linked_clients.client_names, linked_clients.client_count
            FROM public.cases AS c
            LEFT JOIN LATERAL (
              SELECT COALESCE(
                       array_agg(cp.display_name::text ORDER BY cm.granted_at, cm.id),
                       ARRAY[]::text[]
                     ) AS client_names,
                     count(*)::integer AS client_count
              FROM public.case_members AS cm
              JOIN public.client_profiles AS cp
                ON cp.id = cm.client_profile_id
               AND cp.organization_id = cm.organization_id
              WHERE cm.case_id = c.id
                AND cm.role = 'client'
                AND cm.status != 'revoked'
            ) AS linked_clients ON true
            WHERE EXISTS (
              SELECT 1 FROM public.case_members AS cm
              WHERE cm.case_id = c.id
                AND cm.user_id = :acting_user_id
                AND cm.status = 'active')
              AND (:include_archived OR c.archived_at IS NULL)
              {client_filter}
            ORDER BY c.updated_at DESC, c.id
            """
        ),
        params,
    )
    return [
        CaseListResponse.model_validate(dict(row))
        for row in result.mappings().all()
    ]


async def get_case_membership(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
) -> CaseAccess | None:
    result = await session.execute(
        text(
            """
            SELECT role, permissions
            FROM public.case_members
            WHERE case_id = :case_id
              AND user_id = :acting_user_id
              AND status = 'active'
            """
        ),
        {"acting_user_id": acting_user_id, "case_id": case_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        return None
    return CaseAccess(
        case_id=case_id,
        role=row["role"],
        permissions=row["permissions"],
    )


async def get_case(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
) -> CaseResponse | None:
    result = await session.execute(
        text(
            f"""
            SELECT {_CASE_FIELDS}
            FROM public.cases AS c
            WHERE c.id = :case_id
              AND EXISTS (
                SELECT 1 FROM public.case_members AS cm
                WHERE cm.case_id = :case_id
                  AND cm.user_id = :acting_user_id
                  AND cm.status = 'active')
            """
        ),
        {"acting_user_id": acting_user_id, "case_id": case_id},
    )
    row = result.mappings().one_or_none()
    return CaseResponse.model_validate(dict(row)) if row is not None else None


async def list_case_members(
    session: AsyncSession,
    *,
    case_id: UUID,
) -> list[CaseMemberResponse]:
    result = await session.execute(
        text(
            """
            SELECT cm.id, cm.case_id, cm.user_id, cm.client_profile_id,
                   cp.client_id, cp.display_name AS client_name,
                   cm.role, cm.permissions, cm.status, cm.granted_at, cm.revoked_at
            FROM public.case_members AS cm
            LEFT JOIN public.client_profiles AS cp
              ON cm.role = 'client'
             AND cp.id = cm.client_profile_id
             AND cp.organization_id = cm.organization_id
            WHERE cm.case_id = :case_id
              AND cm.status != 'revoked'
            ORDER BY cm.granted_at, cm.id
            """
        ),
        {"case_id": case_id},
    )
    return [
        CaseMemberResponse.model_validate(dict(row))
        for row in result.mappings().all()
    ]


async def add_case_member(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
    payload: CaseMemberCreate,
) -> CaseMemberResponse | None:
    row = (
        await session.execute(
            text(
                """
                SELECT organization_id
                FROM public.cases
                WHERE id = :case_id
                """
            ),
            {"case_id": case_id},
        )
    ).mappings().one_or_none()
    if row is None:
        return None
    organization_id = row["organization_id"]
    member = (
        await session.execute(
            text(
                """
                INSERT INTO public.case_members
                  (case_id, organization_id, user_id, role, permissions, granted_by)
                VALUES
                  (:case_id, :organization_id, :user_id, :role,
                   CAST(:permissions AS jsonb), :acting_user_id)
                ON CONFLICT (case_id, user_id) DO UPDATE
                  SET role = EXCLUDED.role,
                      permissions = EXCLUDED.permissions,
                      status = 'active',
                      revoked_at = NULL,
                      granted_by = EXCLUDED.granted_by
                RETURNING id, case_id, user_id, role, permissions, status,
                          granted_at, revoked_at
                """
            ),
            {
                "case_id": case_id,
                "organization_id": organization_id,
                "user_id": payload.user_id,
                "role": payload.role,
                "permissions": json.dumps(payload.permissions),
                "acting_user_id": acting_user_id,
            },
        )
    ).mappings().one_or_none()
    return (
        CaseMemberResponse.model_validate(dict(member))
        if member is not None
        else None
    )


async def revoke_case_member(
    session: AsyncSession,
    *,
    case_id: UUID,
    member_id: UUID,
) -> CaseMemberResponse | None:
    result = await session.execute(
        text(
            """
            UPDATE public.case_members
            SET status = 'revoked', revoked_at = now()
            WHERE case_id = :case_id
              AND id = :member_id
              AND role != 'lead_lawyer'
            RETURNING id, case_id, user_id, role, permissions, status,
                      granted_at, revoked_at
            """
        ),
        {"case_id": case_id, "member_id": member_id},
    )
    row = result.mappings().one_or_none()
    return CaseMemberResponse.model_validate(dict(row)) if row is not None else None


async def list_case_audit(
    session: AsyncSession,
    *,
    case_id: UUID,
) -> list[AuditLogResponse]:
    result = await session.execute(
        text(
            """
            SELECT id, occurred_at, actor_user_id, actor_role, action,
                   object_type, object_id, request_id
            FROM public.audit_logs
            WHERE case_id = :case_id
            ORDER BY occurred_at DESC, id DESC
            LIMIT 200
            """
        ),
        {"case_id": case_id},
    )
    return [
        AuditLogResponse.model_validate(dict(row))
        for row in result.mappings().all()
    ]


async def create_case_invitation(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
    payload: InvitationCreate,
    token_hash: bytes,
    expires_at,
) -> InvitationResponse | None:
    profile = (
        await session.execute(
            text(
                """
                SELECT cp.id, cp.organization_id, cp.email::text
                FROM public.client_profiles cp
                JOIN public.cases c ON c.id = :case_id
                  AND c.organization_id = cp.organization_id
                WHERE cp.id = :profile_id
                  AND cp.organization_id = c.organization_id
                """
            ),
            {"case_id": case_id, "profile_id": payload.client_profile_id},
        )
    ).mappings().one_or_none()
    if profile is None or profile["email"] is None:
        return None
    await session.execute(
        text(
            """
            UPDATE public.case_invitations
            SET revoked_at = now()
            WHERE case_id = :case_id
              AND client_profile_id = :profile_id
              AND accepted_at IS NULL
              AND revoked_at IS NULL
            """
        ),
        {"case_id": case_id, "profile_id": payload.client_profile_id},
    )
    row = (
        await session.execute(
            text(
                """
                INSERT INTO public.case_invitations
                  (case_id, organization_id, client_profile_id, email,
                   client_reference, token_hash, expires_at, created_by)
                VALUES
                  (:case_id, :organization_id, :profile_id, CAST(:email AS citext),
                   :reference, :token_hash, :expires_at, :acting_user_id)
                RETURNING id, case_id, client_profile_id, email::text,
                          expires_at, accepted_at, revoked_at
                """
            ),
            {
                "case_id": case_id,
                "organization_id": profile["organization_id"],
                "profile_id": payload.client_profile_id,
                "email": profile["email"],
                "reference": f"client-{uuid4()}",
                "token_hash": token_hash,
                "expires_at": expires_at,
                "acting_user_id": acting_user_id,
            },
        )
    ).mappings().one()
    return InvitationResponse.model_validate(dict(row))


async def revoke_case_invitation(
    session: AsyncSession,
    *,
    case_id: UUID,
    invitation_id: UUID,
) -> InvitationResponse | None:
    row = (
        await session.execute(
            text(
                """
                UPDATE public.case_invitations
                SET revoked_at = now()
                WHERE case_id = :case_id
                  AND id = :invitation_id
                  AND accepted_at IS NULL
                  AND revoked_at IS NULL
                RETURNING id, case_id, client_profile_id, email::text,
                          expires_at, accepted_at, revoked_at
                """
            ),
            {"case_id": case_id, "invitation_id": invitation_id},
        )
    ).mappings().one_or_none()
    return InvitationResponse.model_validate(dict(row)) if row is not None else None


async def create_case(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    payload: CaseCreate,
) -> CaseResponse:
    organization_id = await resolve_actor_organization(session, acting_user_id)
    case_id = uuid4()
    await session.execute(
        text(
            """
            INSERT INTO public.cases
              (id, organization_id, reference_no, title, case_type, court,
               court_case_no, jurisdiction, opposing_party, description,
               internal_notes, client_objectives, status, current_stage, created_by)
            VALUES
              (:id, :organization_id, :reference_no, :title, :case_type, :court,
               :court_case_no, :jurisdiction, :opposing_party, :description,
               :internal_notes, :client_objectives, 'open', :current_stage, :acting_user_id)
            """
        ),
        {
            "id": case_id,
            "organization_id": organization_id,
            "acting_user_id": acting_user_id,
            "current_stage": DEFAULT_CASE_STAGES[0][0],
            **payload.model_dump(),
        },
    )
    await session.execute(
        text(
            """
            INSERT INTO public.case_members
              (case_id, organization_id, user_id, role, permissions, granted_by)
            VALUES
              (:case_id, :organization_id, :acting_user_id, 'lead_lawyer',
               CAST(:permissions AS jsonb), :acting_user_id)
            """
        ),
        {
            "case_id": case_id,
            "organization_id": organization_id,
            "acting_user_id": acting_user_id,
            "permissions": '{"can_edit_case":true,"can_close_case":true}',
        },
    )
    await insert_default_stages(
        session,
        case_id=case_id,
        organization_id=organization_id,
    )
    case = await get_case(
        session,
        acting_user_id=acting_user_id,
        case_id=case_id,
    )
    if case is None:
        raise RuntimeError("Newly created case is not visible to its lead lawyer.")
    return case


async def insert_default_stages(
    session: AsyncSession,
    *,
    case_id: UUID,
    organization_id: UUID,
) -> None:
    for position, (name, client_label) in enumerate(DEFAULT_CASE_STAGES, start=1):
        await session.execute(
            text(
                """
                INSERT INTO public.case_stages
                  (case_id, organization_id, position, name, client_label, status)
                VALUES
                  (:case_id, :organization_id, :position, :name, :client_label,
                   :status)
                """
            ),
            {
                "case_id": case_id,
                "organization_id": organization_id,
                "position": position,
                "name": name,
                "client_label": client_label,
                "status": "current" if position == 1 else "pending",
            },
        )


async def patch_case(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
    payload: CasePatch,
) -> CaseResponse | None:
    updates = payload.model_dump(exclude_unset=True)
    columns = {
        "reference_no": "reference_no",
        "title": "title",
        "case_type": "case_type",
        "court": "court",
        "court_case_no": "court_case_no",
        "jurisdiction": "jurisdiction",
        "opposing_party": "opposing_party",
        "description": "description",
        "internal_notes": "internal_notes",
        "client_objectives": "client_objectives",
        "status": "status",
    }
    assignments = ", ".join(f"{columns[field]} = :{field}" for field in updates)
    result = await session.execute(
        text(
            f"""
            UPDATE public.cases AS c
            SET {assignments}, updated_at = now()
            WHERE c.id = :case_id
              AND EXISTS (
                SELECT 1 FROM public.case_members AS cm
                WHERE cm.case_id = :case_id
                  AND cm.user_id = :acting_user_id
                  AND cm.status = 'active')
            RETURNING {_CASE_FIELDS}
            """
        ),
        {
            **updates,
            "acting_user_id": acting_user_id,
            "case_id": case_id,
        },
    )
    row = result.mappings().one_or_none()
    return CaseResponse.model_validate(dict(row)) if row is not None else None


async def set_case_archived(
    session: AsyncSession,
    *,
    acting_user_id: UUID,
    case_id: UUID,
    archived: bool,
) -> CaseResponse | None:
    """Soft delete: only archived_at/archived_by change; nothing is removed."""
    result = await session.execute(
        text(
            f"""
            UPDATE public.cases AS c
            SET archived_at = CASE WHEN :archived THEN now() END,
                archived_by = CASE WHEN :archived THEN CAST(:acting_user_id AS uuid) END,
                updated_at = now()
            WHERE c.id = :case_id
              AND (c.archived_at IS NULL) = :archived
            RETURNING {_CASE_FIELDS}
            """
        ),
        {"acting_user_id": acting_user_id, "case_id": case_id, "archived": archived},
    )
    row = result.mappings().one_or_none()
    return CaseResponse.model_validate(dict(row)) if row is not None else None
