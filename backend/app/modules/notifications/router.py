from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.core.db import DbSession
from app.modules.audit import service as audit
from app.modules.audit.actions import Action
from app.modules.notifications import service
from app.modules.notifications.schemas import (
    ChannelCreate,
    ChannelCreated,
    ChannelRead,
    ChannelUpdate,
    DeliveryRead,
)
from app.modules.organizations.deps import AdminMember

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _get(db, member, channel_id: int):
    channel = service.get_channel(db, member.organization_id, channel_id)
    if channel is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Channel not found")
    return channel


def _audit(db, member, action: str, channel_id: int, name: str, kind: str) -> None:
    audit.record(db, member.organization_id, member.user_id, action, target_type="channel",
                 target_id=channel_id, target_label=name, details={"kind": kind})  # fmt: skip


@router.get("/channels", response_model=list[ChannelRead])
def list_channels(member: AdminMember, db: DbSession):
    return service.list_channels(db, member.organization_id)


@router.post("/channels", response_model=ChannelCreated, status_code=status.HTTP_201_CREATED)
def create_channel(data: ChannelCreate, member: AdminMember, db: DbSession):
    try:
        channel, generated = service.create_channel(db, member.organization_id, data)
    except service.InvalidChannelError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    _audit(db, member, Action.CHANNEL_CREATED, channel.id, channel.name, channel.kind)
    return ChannelCreated(**ChannelRead.model_validate(channel).model_dump(), signing_secret=generated)


@router.patch("/channels/{channel_id}", response_model=ChannelRead)
def update_channel(channel_id: int, data: ChannelUpdate, member: AdminMember, db: DbSession):
    channel = _get(db, member, channel_id)
    try:
        channel = service.update_channel(db, channel, data)
    except service.InvalidChannelError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    _audit(db, member, Action.CHANNEL_UPDATED, channel.id, channel.name, channel.kind)
    return channel


@router.delete("/channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(channel_id: int, member: AdminMember, db: DbSession):
    channel = _get(db, member, channel_id)
    name, kind = channel.name, channel.kind
    db.delete(channel)
    db.commit()
    _audit(db, member, Action.CHANNEL_DELETED, channel_id, name, kind)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/channels/{channel_id}/test", response_model=DeliveryRead)
def test_channel(channel_id: int, member: AdminMember, db: DbSession):
    channel = _get(db, member, channel_id)
    delivery = service.send_test(db, channel)
    _audit(db, member, Action.CHANNEL_TESTED, channel.id, channel.name, channel.kind)
    return delivery


@router.get("/deliveries", response_model=list[DeliveryRead])
def list_deliveries(member: AdminMember, db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    return service.list_deliveries(db, member.organization_id, limit)
