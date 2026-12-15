from fastapi import APIRouter, HTTPException, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.inventory.deps import ApiDep
from app.modules.organizations.deps import AnalystMember, OrgMember
from app.modules.schedules import service
from app.modules.schedules.schemas import ScheduleRead, ScheduleWrite

router = APIRouter(prefix="/apis/{api_id}/schedule", tags=["schedules"])


@router.get("", response_model=ScheduleRead | None)
def get_schedule(api: ApiDep, _: OrgMember, db: DbSession):
    return service.get_schedule(db, api)


@router.put("", response_model=ScheduleRead)
def put_schedule(data: ScheduleWrite, api: ApiDep, member: AnalystMember, db: DbSession):
    try:
        sched, created = service.upsert(db, api, data, member.user_id)
    except service.InvalidCronError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    audit.record(
        db, member.organization_id, member.user_id,
        Action.SCHEDULE_CREATED if created else Action.SCHEDULE_UPDATED,
        target_type="api", target_id=api.id, target_label=api.name,
        details={"cron": sched.cron, "enabled": sched.enabled, "modules": sched.modules},
    )  # fmt: skip
    return sched


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(api: ApiDep, member: AnalystMember, db: DbSession):
    sched = service.get_schedule(db, api)
    if sched is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No schedule for this API")
    service.delete(db, sched)
    audit.record(db, member.organization_id, member.user_id, Action.SCHEDULE_DELETED, target_type="api",
                 target_id=api.id, target_label=api.name)  # fmt: skip
    return Response(status_code=status.HTTP_204_NO_CONTENT)
