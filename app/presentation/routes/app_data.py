"""Authenticated project app-data routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.application.contracts.generated_app import DataField, RecordIdentifier
from app.application.dto.app_data import (
    CreateCollectionCommand,
    CreateDatabaseCommand,
    RecordValuesCommand,
    RenameDatabaseCommand,
    UpdateCollectionCommand,
)
from app.application.use_cases.app_data import AppDataService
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
from app.domain.entities.user import User
from app.presentation.content import require_json_content_type
from app.presentation.dependencies import (
    get_app_data_service,
    get_current_builder,
    get_read_app_data_service,
    rate_limit,
)
from app.presentation.schemas.app_data import (
    AppDataSnapshotResponse,
    CollectionRequest,
    CollectionResponse,
    DatabaseRequest,
    DatabaseResponse,
    RecordRequest,
    RecordResponse,
)

router = APIRouter(tags=["app-data"])

AppDataServiceDep = Annotated[AppDataService, Depends(get_app_data_service)]
ReadAppDataServiceDep = Annotated[AppDataService, Depends(get_read_app_data_service)]
BuilderDep = Annotated[User, Depends(get_current_builder)]
AppDataWriteLimit = Annotated[
    None,
    Depends(rate_limit("app-data", "app_data_write_rate_limit")),
]


@router.get(
    "/projects/{project_id}/app-data",
    response_model=AppDataSnapshotResponse,
)
async def get_project_app_data(
    project_id: str,
    user: BuilderDep,
    service: ReadAppDataServiceDep,
) -> AppDataSnapshotResponse:
    """Return the project's databases, collections, and records in one request.

    The editor's data panel needs all three, and asking for them separately
    made the panel wait for a chain of round trips before it could render.
    """
    snapshot = await service.get_snapshot(user.id, project_id)
    return AppDataSnapshotResponse(
        databases=[_database_response(database) for database in snapshot.databases],
        collections=[_collection_response(collection) for collection in snapshot.collections],
        recordsByCollection={
            collection_id: [_record_response(record) for record in records]
            for collection_id, records in snapshot.records_by_collection.items()
        },
    )


@router.get(
    "/projects/{project_id}/databases",
    response_model=list[DatabaseResponse],
)
async def list_databases(
    project_id: str,
    user: BuilderDep,
    service: ReadAppDataServiceDep,
) -> list[DatabaseResponse]:
    databases = await service.list_databases(user.id, project_id)
    return [_database_response(database) for database in databases]


@router.post(
    "/projects/{project_id}/databases",
    response_model=DatabaseResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_json_content_type)],
)
async def create_database(
    project_id: str,
    body: DatabaseRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> DatabaseResponse:
    database = await service.create_database(
        user.id,
        project_id,
        CreateDatabaseCommand(name=body.name),
    )
    return _database_response(database)


@router.patch(
    "/projects/{project_id}/databases/{database_id}",
    response_model=DatabaseResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def rename_database(
    project_id: str,
    database_id: str,
    body: DatabaseRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> DatabaseResponse:
    database = await service.rename_database(
        user.id,
        project_id,
        database_id,
        RenameDatabaseCommand(name=body.name),
    )
    return _database_response(database)


@router.delete(
    "/projects/{project_id}/databases/{database_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_database(
    project_id: str,
    database_id: str,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> Response:
    await service.delete_database(user.id, project_id, database_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/collections",
    response_model=list[CollectionResponse],
)
async def list_collections(
    project_id: str,
    user: BuilderDep,
    service: ReadAppDataServiceDep,
    database_id: Annotated[str | None, Query(alias="databaseId")] = None,
) -> list[CollectionResponse]:
    collections = await service.list_collections(user.id, project_id, database_id)
    return [_collection_response(collection) for collection in collections]


@router.post(
    "/projects/{project_id}/collections",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_json_content_type)],
)
async def create_collection(
    project_id: str,
    body: CollectionRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> CollectionResponse:
    collection = await service.create_collection(
        user.id,
        project_id,
        CreateCollectionCommand(
            name=body.name,
            database_id=body.databaseId,
            fields=[_domain_field(field) for field in body.fields],
            identifier=_domain_identifier(body.identifier),
        ),
    )
    return _collection_response(collection)


@router.get(
    "/projects/{project_id}/collections/{collection_id}",
    response_model=CollectionResponse,
)
async def get_collection(
    project_id: str,
    collection_id: str,
    user: BuilderDep,
    service: ReadAppDataServiceDep,
) -> CollectionResponse:
    collection = await service.get_collection(user.id, project_id, collection_id)
    return _collection_response(collection)


@router.put(
    "/projects/{project_id}/collections/{collection_id}",
    response_model=CollectionResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def update_collection(
    project_id: str,
    collection_id: str,
    body: CollectionRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> CollectionResponse:
    collection = await service.update_collection(
        user.id,
        project_id,
        collection_id,
        UpdateCollectionCommand(
            name=body.name,
            fields=[_domain_field(field) for field in body.fields],
            identifier=_domain_identifier(body.identifier),
        ),
    )
    return _collection_response(collection)


@router.delete(
    "/projects/{project_id}/collections/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_collection(
    project_id: str,
    collection_id: str,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> Response:
    await service.delete_collection(user.id, project_id, collection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/projects/{project_id}/collections/{collection_id}/records",
    response_model=list[RecordResponse],
)
async def list_records(
    project_id: str,
    collection_id: str,
    user: BuilderDep,
    service: ReadAppDataServiceDep,
) -> list[RecordResponse]:
    records = await service.list_records(user.id, project_id, collection_id)
    return [_record_response(record) for record in records]


@router.post(
    "/projects/{project_id}/collections/{collection_id}/records",
    response_model=RecordResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_json_content_type)],
)
async def create_record(
    project_id: str,
    collection_id: str,
    body: RecordRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> RecordResponse:
    record = await service.create_record(
        user.id,
        project_id,
        collection_id,
        RecordValuesCommand(values=dict(body.values)),
    )
    return _record_response(record)


@router.put(
    "/projects/{project_id}/collections/{collection_id}/records/{record_id}",
    response_model=RecordResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def update_record(
    project_id: str,
    collection_id: str,
    record_id: str,
    body: RecordRequest,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> RecordResponse:
    record = await service.update_record(
        user.id,
        project_id,
        collection_id,
        record_id,
        RecordValuesCommand(values=dict(body.values)),
    )
    return _record_response(record)


@router.delete(
    "/projects/{project_id}/collections/{collection_id}/records/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_record(
    project_id: str,
    collection_id: str,
    record_id: str,
    user: BuilderDep,
    service: AppDataServiceDep,
    _: AppDataWriteLimit,
) -> Response:
    await service.delete_record(user.id, project_id, collection_id, record_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _database_response(database: ProjectDatabase) -> DatabaseResponse:
    return DatabaseResponse(
        id=database.id,
        projectId=database.project_id,
        name=database.name,
        createdAt=database.created_at,
        updatedAt=database.updated_at,
    )


def _collection_response(collection: DataCollection) -> CollectionResponse:
    return CollectionResponse(
        id=collection.id,
        projectId=collection.project_id,
        databaseId=collection.database_id,
        name=collection.name,
        fields=[_contract_field(field) for field in collection.fields],
        identifier=(
            RecordIdentifier(
                key=collection.identifier.key,
                type=collection.identifier.type,
                generation=collection.identifier.generation,
            )
            if collection.identifier
            else None
        ),
        createdAt=collection.created_at,
        updatedAt=collection.updated_at,
    )


def _record_response(record: DataRecord) -> RecordResponse:
    return RecordResponse(
        id=record.id,
        projectId=record.project_id,
        collectionId=record.collection_id,
        values=dict(record.values),
        createdAt=record.created_at,
        updatedAt=record.updated_at,
    )


def _contract_field(field: DataFieldEntity) -> DataField:
    return DataField(
        id=field.id,
        key=field.key,
        label=field.label,
        type=field.type,
        required=field.required,
    )


def _domain_field(field: DataField) -> DataFieldEntity:
    return DataFieldEntity(
        id=field.id,
        key=field.key,
        label=field.label,
        type=field.type,
        required=field.required,
    )


def _domain_identifier(
    identifier: RecordIdentifier | None,
) -> RecordIdentifierEntity | None:
    if identifier is None:
        return None
    return RecordIdentifierEntity(
        key=identifier.key,
        type=identifier.type,
        generation=identifier.generation,
    )
