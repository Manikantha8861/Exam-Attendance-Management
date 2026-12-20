"""Private media contract. No public URL or filesystem adapter is enabled."""
from dataclasses import dataclass
from typing import BinaryIO, Protocol
from uuid import UUID


@dataclass(frozen=True)
class MediaReference:
    tenant_id: UUID
    object_id: UUID
    purpose: str


class PrivateMediaStore(Protocol):
    def put(self, reference: MediaReference, content: BinaryIO, *, content_type: str) -> None:
        """Store only after server-side authorization and content validation."""
        ...

    def open_authorized(self, reference: MediaReference, *, authorized_tenant_id: UUID,
                        authorized_purpose: str) -> BinaryIO:
        """Check ownership and purpose before opening private content."""
        ...
