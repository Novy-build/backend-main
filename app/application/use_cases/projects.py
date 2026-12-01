"""Project persistence use cases."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.application.contracts.generated_app import DataField, RecordIdentifier
from app.application.contracts.project import (
    DataCollectionContract,
    TemplateDataBlueprint,
    TemplatePayload,
)
from app.application.dto.project import (
    CreateProjectCommand,
    ImportProjectCommand,
    RenameProjectCommand,
    SaveProjectDocumentCommand,
)
from app.application.ports.id_generator import IdGenerator
from app.application.ports.project_provisioner import ProjectProvisioner
from app.application.projects.validation import (
    SUPPORTED_PROJECT_SCHEMA_VERSION,
    build_entities,
    default_record_identifier_key,
    validate_app_data_store,
    validate_fields,
    validate_project_document,
    validate_record_identifier,
    validate_record_values,
)
from app.domain.entities.app_data import (
    DataCollection,
    DataRecord,
    ProjectDatabase,
)
from app.domain.entities.app_data import (
    DataField as DataFieldEntity,
)
from app.domain.entities.app_data import (
    RecordIdentifier as RecordIdentifierEntity,
)
from app.domain.entities.project import Project
from app.domain.errors import (
    InvalidProjectError,
    ProjectAlreadyExistsError,
    ProjectNotFoundError,
)
from app.domain.repositories.project_repository import ProjectRepository

_SCREEN_PATH_PATTERN = re.compile(r"[^a-z0-9]+")


class ProjectService:
    def __init__(
        self,
        *,
        projects: ProjectRepository,
        provisioner: ProjectProvisioner,
        ids: IdGenerator,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._projects = projects
        self._provisioner = provisioner
        self._ids = ids
        self._now = now or (lambda: datetime.now(UTC))

    async def list_projects(self, owner_id: UUID) -> list[Project]:
        return await self._projects.list_by_owner(owner_id)

    async def get_project(self, owner_id: UUID, project_id: str) -> Project:
        project = await self._projects.get(project_id, owner_id)
        if project is None:
            raise ProjectNotFoundError()
        return project

    async def create_project(self, owner_id: UUID, command: CreateProjectCommand) -> Project:
        name = _normalize_name(command.name)
        now = self._now()
        template = command.template
        project_id = self._ids.new_id("project")
        screen_ids = _screen_id_map(template, self._ids)
        collection_ids = _collection_id_map(template.data, self._ids)
        screens = _instantiate_screens(
            template,
            screen_ids=screen_ids,
            collection_ids=collection_ids,
        )
        document = {
            "schemaVersion": SUPPORTED_PROJECT_SCHEMA_VERSION,
            "id": project_id,
            "name": name,
            "projectType": template.projectType,
            "createdAt": now.isoformat(),
            "updatedAt": now.isoformat(),
            "screens": screens,
        }
        _, canonical = validate_project_document(
            document,
            project_id=project_id,
            name=name,
            created_at=now,
            updated_at=now,
        )
        project = Project(
            id=project_id,
            owner_id=owner_id,
            name=name,
            project_type=template.projectType,
            schema_version=SUPPORTED_PROJECT_SCHEMA_VERSION,
            document=canonical,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        databases, collections, records = _build_template_data(
            template.data,
            project_id=project_id,
            collection_ids=collection_ids,
            ids=self._ids,
            now=now,
        )
        return await self._provisioner.create(
            project=project,
            databases=databases,
            collections=collections,
            records=records,
        )

    async def save_document(
        self,
        owner_id: UUID,
        command: SaveProjectDocumentCommand,
    ) -> Project:
        project = await self.get_project(owner_id, command.project_id)
        document = {
            **project.document,
            "schemaVersion": command.schema_version,
            "screens": command.screens,
            "projectType": project.project_type,
        }
        if command.design_system is not None:
            document["designSystem"] = command.design_system
        _, canonical = validate_project_document(
            document,
            project_id=project.id,
            name=project.name,
            created_at=project.created_at,
            updated_at=project.updated_at,
        )
        return await self._projects.update_document(
            project.id,
            owner_id,
            document=canonical,
            schema_version=command.schema_version,
            expected_revision=command.expected_revision,
        )

    async def rename_project(self, owner_id: UUID, command: RenameProjectCommand) -> Project:
        name = _normalize_name(command.name)
        return await self._projects.rename(command.project_id, owner_id, name)

    async def duplicate_project(self, owner_id: UUID, project_id: str) -> Project:
        source = await self.get_project(owner_id, project_id)
        now = self._now()
        copy_id = self._ids.new_id("project")
        document = copy.deepcopy(source.document)
        document["id"] = copy_id
        document["name"] = f"{source.name} (copy)"
        document["createdAt"] = now.isoformat()
        document["updatedAt"] = now.isoformat()
        return await self._projects.create(
            Project(
                id=copy_id,
                owner_id=owner_id,
                name=f"{source.name} (copy)",
                project_type=source.project_type,
                schema_version=source.schema_version,
                document=document,
                revision=1,
                created_at=now,
                updated_at=now,
            )
        )

    async def delete_project(self, owner_id: UUID, project_id: str) -> None:
        deleted = await self._projects.delete(project_id, owner_id)
        if not deleted:
            raise ProjectNotFoundError()

    async def import_project(self, owner_id: UUID, command: ImportProjectCommand) -> Project:
        raw = command.project
        project_id = raw.get("id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise InvalidProjectError(
                details={"issues": [{"path": "project.id", "message": "A project id is required."}]}
            )
        if await self._projects.exists(project_id):
            raise ProjectAlreadyExistsError()

        name = _normalize_name(_string(raw.get("name"), "project.name"))
        project_type = raw.get("projectType", "app")
        if project_type not in {"app", "website"}:
            raise InvalidProjectError(
                details={
                    "issues": [
                        {
                            "path": "project.projectType",
                            "message": "Project type must be app or website.",
                        }
                    ]
                }
            )
        schema_version = raw.get("schemaVersion")
        if not isinstance(schema_version, int) or isinstance(schema_version, bool):
            raise InvalidProjectError(
                details={
                    "issues": [
                        {
                            "path": "project.schemaVersion",
                            "message": "A schema version is required.",
                        }
                    ]
                }
            )
        created_at = _parse_datetime(raw.get("createdAt"), "project.createdAt")
        updated_at = _parse_datetime(raw.get("updatedAt"), "project.updatedAt")
        _, canonical = validate_project_document(
            raw,
            project_id=project_id,
            name=name,
            created_at=created_at,
            updated_at=updated_at,
        )

        databases: list[ProjectDatabase] = []
        collections: list[DataCollection] = []
        records: list[DataRecord] = []
        if command.app_data is not None:
            validate_app_data_store(command.app_data, project_id)
            databases, collections, records = build_entities(command.app_data)

        now = self._now()
        project = Project(
            id=project_id,
            owner_id=owner_id,
            name=name,
            project_type=project_type,
            schema_version=schema_version,
            document=canonical,
            revision=1,
            created_at=created_at,
            updated_at=updated_at,
            imported_at=now,
        )
        return await self._provisioner.create(
            project=project,
            databases=databases,
            collections=collections,
            records=records,
        )


def _normalize_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise InvalidProjectError(
            details={"issues": [{"path": "name", "message": "Enter a project name."}]}
        )
    if len(name) > 200:
        raise InvalidProjectError(
            details={
                "issues": [
                    {"path": "name", "message": "Project names must be 200 characters or fewer."}
                ]
            }
        )
    return name


def _string(value: Any, path: str) -> str:
    if not isinstance(value, str):
        raise InvalidProjectError(
            details={"issues": [{"path": path, "message": "A text value is required."}]}
        )
    return value


def _parse_datetime(value: Any, path: str) -> datetime:
    if not isinstance(value, str):
        raise InvalidProjectError(
            details={"issues": [{"path": path, "message": "A timestamp is required."}]}
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidProjectError(
            details={"issues": [{"path": path, "message": "The timestamp is invalid."}]}
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _screen_id_map(template: TemplatePayload, ids: IdGenerator) -> dict[str, str]:
    screen_ids: dict[str, str] = {}
    for screen in template.screens:
        if screen.id in screen_ids:
            raise InvalidProjectError(
                details={
                    "issues": [
                        {
                            "path": "template.screens",
                            "message": "Template screen ids must be unique.",
                        }
                    ]
                }
            )
        screen_ids[screen.id] = ids.new_id("screen")
    return screen_ids


def _collection_id_map(
    blueprint: TemplateDataBlueprint | None,
    ids: IdGenerator,
) -> dict[str, str]:
    if blueprint is None:
        return {}
    collection_ids: dict[str, str] = {}
    for collection in blueprint.collections:
        if collection.referenceId in collection_ids:
            raise InvalidProjectError(
                details={
                    "issues": [
                        {
                            "path": "template.data.collections",
                            "message": "Template collection references must be unique.",
                        }
                    ]
                }
            )
        collection_ids[collection.referenceId] = ids.new_id("collection")
    return collection_ids


def _instantiate_screens(
    template: TemplatePayload,
    *,
    screen_ids: Mapping[str, str],
    collection_ids: Mapping[str, str],
) -> list[dict[str, Any]]:
    screens: list[dict[str, Any]] = []
    taken_paths: set[str] = set()
    for index, screen in enumerate(template.screens):
        payload = screen.model_dump(mode="json")
        payload["id"] = screen_ids[screen.id]
        candidate = payload.get("path")
        if not isinstance(candidate, str) or not candidate.strip():
            candidate = _screen_path_from_name(screen.name) if index > 0 else "/"
        payload["path"] = _unique_path(candidate, index, taken_paths)
        taken_paths.add(payload["path"])
        payload["nodes"] = [
            _remap_component_node(node, collection_ids) for node in payload["nodes"]
        ]
        payload["routeParameters"] = _remap_route_parameters(
            payload.get("routeParameters"), collection_ids
        )
        payload["logicGraphs"] = [
            _remap_logic_graph(graph, screen_ids=screen_ids, collection_ids=collection_ids)
            for graph in payload["logicGraphs"]
        ]
        screens.append(payload)
    return screens


def _screen_path_from_name(name: str) -> str:
    slug = _SCREEN_PATH_PATTERN.sub("-", name.strip().lower()).strip("-")
    return "/" if not slug or slug == "home" else f"/{slug}"


def _unique_path(candidate: str, index: int, taken: set[str]) -> str:
    if candidate not in taken:
        return candidate
    base = candidate if candidate != "/" else f"/screen-{index + 1}"
    if base not in taken:
        return base
    suffix = 2
    while f"{base}-{suffix}" in taken:
        suffix += 1
    return f"{base}-{suffix}"


def _remap_component_node(
    node: Mapping[str, Any],
    collection_ids: Mapping[str, str],
) -> dict[str, Any]:
    payload = dict(node)
    if payload.get("type") == "listview":
        props = dict(payload.get("props") or {})
        source = props.get("dataSource")
        if isinstance(source, Mapping) and source.get("kind") == "collection":
            props["dataSource"] = {
                **source,
                "collectionId": collection_ids.get(
                    str(source.get("collectionId")), source.get("collectionId")
                ),
            }
        payload["props"] = props
    children = payload.get("children")
    if isinstance(children, list):
        payload["children"] = [
            _remap_component_node(child, collection_ids) if isinstance(child, Mapping) else child
            for child in children
        ]
    return payload


def _remap_route_parameters(
    parameters: Any,
    collection_ids: Mapping[str, str],
) -> Any:
    if not isinstance(parameters, list):
        return parameters
    remapped: list[Any] = []
    for parameter in parameters:
        if not isinstance(parameter, Mapping):
            remapped.append(parameter)
            continue
        source = parameter.get("source")
        if isinstance(source, Mapping) and source.get("kind") == "record-id":
            remapped.append(
                {
                    **parameter,
                    "source": {
                        **source,
                        "collectionId": collection_ids.get(
                            str(source.get("collectionId")), source.get("collectionId")
                        ),
                    },
                }
            )
        else:
            remapped.append(dict(parameter))
    return remapped


def _remap_logic_graph(
    graph: Mapping[str, Any],
    *,
    screen_ids: Mapping[str, str],
    collection_ids: Mapping[str, str],
) -> dict[str, Any]:
    payload = dict(graph)
    nodes: list[Any] = []
    for node in graph.get("nodes") or []:
        if not isinstance(node, Mapping):
            nodes.append(node)
            continue
        node_payload = dict(node)
        action = node_payload.get("payload")
        if node_payload.get("kind") == "action" and isinstance(action, Mapping):
            action_payload = dict(action)
            if action_payload.get("type") == "navigate":
                target = action_payload.get("targetScreenId")
                if isinstance(target, str):
                    action_payload["targetScreenId"] = screen_ids.get(target, target)
                context = action_payload.get("recordContext")
                if isinstance(context, Mapping):
                    action_payload["recordContext"] = {
                        **context,
                        "collectionId": collection_ids.get(
                            str(context.get("collectionId")), context.get("collectionId")
                        ),
                    }
            elif isinstance(action_payload.get("collectionId"), str):
                action_payload["collectionId"] = collection_ids.get(
                    action_payload["collectionId"], action_payload["collectionId"]
                )
            node_payload["payload"] = action_payload
        nodes.append(node_payload)
    payload["nodes"] = nodes
    return payload


def _build_template_data(
    blueprint: TemplateDataBlueprint | None,
    *,
    project_id: str,
    collection_ids: Mapping[str, str],
    ids: IdGenerator,
    now: datetime,
) -> tuple[list[ProjectDatabase], list[DataCollection], list[DataRecord]]:
    if blueprint is None or not blueprint.collections:
        return [], [], []

    database_id = ids.new_id("database")
    database = ProjectDatabase(
        id=database_id,
        project_id=project_id,
        name=blueprint.databaseName,
        created_at=now,
        updated_at=now,
    )
    collections: list[DataCollection] = []
    records: list[DataRecord] = []
    for item in blueprint.collections:
        collection_id = collection_ids[item.referenceId]
        identifier = item.identifier or RecordIdentifier(
            key=default_record_identifier_key(item.name),
            type="string",
            generation="backend",
        )
        validate_fields(item.fields)
        validate_record_identifier(identifier, item.fields)
        contract_collection = DataCollectionContract(
            id=collection_id,
            projectId=project_id,
            databaseId=database_id,
            name=item.name,
            fields=item.fields,
            identifier=identifier,
            createdAt=now,
            updatedAt=now,
        )
        for values in item.records:
            validate_record_values(contract_collection, values)
            records.append(
                DataRecord(
                    id=ids.new_id("record"),
                    project_id=project_id,
                    collection_id=collection_id,
                    values=dict(values),
                    created_at=now,
                    updated_at=now,
                )
            )
        collections.append(
            DataCollection(
                id=collection_id,
                project_id=project_id,
                database_id=database_id,
                name=item.name,
                fields=tuple(_domain_field(field) for field in item.fields),
                identifier=RecordIdentifierEntity(
                    key=identifier.key,
                    type=identifier.type,
                    generation=identifier.generation,
                ),
                created_at=now,
                updated_at=now,
            )
        )
    return [database], collections, records


def _domain_field(field: DataField) -> DataFieldEntity:
    return DataFieldEntity(
        id=field.id,
        key=field.key,
        label=field.label,
        type=field.type,
        required=field.required,
    )
