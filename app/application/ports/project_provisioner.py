"""Atomic project provisioning boundary.

A template project and its starter database/collections/records must be
created in one transaction. Implementations own that transaction so the
application layer never coordinates commits across repositories.
"""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.app_data import DataCollection, DataRecord, ProjectDatabase
from app.domain.entities.project import Project


class ProjectProvisioner(Protocol):
    async def create(
        self,
        *,
        project: Project,
        databases: list[ProjectDatabase],
        collections: list[DataCollection],
        records: list[DataRecord],
    ) -> Project: ...
