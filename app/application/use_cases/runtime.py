"""Public generated-application runtime for approved non-AI server actions."""

from __future__ import annotations

from typing import Any

from email_validator import EmailNotValidError, validate_email

from app.application.contracts.generated_app import (
    ActionNode,
    DeleteRecordPayload,
    GeneratedAppManifest,
    GetRecordPayload,
    GetRecordsPayload,
    InsertRecordPayload,
    LogicGraph,
    SendEmailPayload,
    SessionExpression,
    UpdateRecordPayload,
)
from app.application.ports.email_delivery import EmailDelivery, EmailMessage
from app.application.ports.id_generator import IdGenerator
from app.application.projects.validation import validate_record_values
from app.application.use_cases.runtime_rag import RuntimeRagService
from app.domain.entities.app_data import DataCollection, DataRecord, DataValue
from app.domain.entities.app_version import AppVersion
from app.domain.entities.rag import RuntimeJsonValue
from app.domain.errors import (
    AppDataNotFoundError,
    InvalidRuntimeInputError,
    RuntimeActionNotFoundError,
    RuntimeAppNotFoundError,
    RuntimeAuthRequiredError,
    RuntimeCollectionNotFoundError,
    UnsupportedCapabilityError,
)
from app.domain.repositories.app_data_repository import AppDataRepository
from app.domain.repositories.app_version_repository import AppVersionRepository
from app.domain.repositories.project_repository import ProjectRepository

_UNSUPPORTED_PREFIXES = (
    "rag-",
    "document-",
    "text-split",
    "embedding-",
    "vector-",
    "chat-",
    "query-",
    "rerank",
    "prompt-",
    "llm-",
    "memory",
    "ai-agent",
    "cv-",
)
_RAG_ACTION_TYPES = {
    "document-load",
    "document-upload",
    "text-split",
    "embedding-generate",
    "rerank",
    "prompt-template",
    "memory",
    "vector-store",
    "ai-agent",
}


class RuntimeService:
    def __init__(
        self,
        *,
        versions: AppVersionRepository,
        projects: ProjectRepository,
        app_data: AppDataRepository,
        ids: IdGenerator,
        email: EmailDelivery,
        rag: RuntimeRagService | None = None,
    ) -> None:
        self._versions = versions
        self._projects = projects
        self._app_data = app_data
        self._ids = ids
        self._email = email
        self._rag = rag

    async def list_records(self, app_id: str, collection_id: str) -> list[DataRecord]:
        version, manifest = await self._load(app_id)
        await self._declared_collection(version, manifest, collection_id)
        records = await self._app_data.list_records(
            version.project_id,
            collection_id,
            version.owner_id,
            scope=version.data_scope,
        )
        declared_fields = _declared_field_ids(manifest, collection_id)
        return [_project_record(record, declared_fields) for record in records]

    async def execute_upload(
        self,
        app_id: str,
        action_id: str,
        *,
        inputs: dict[str, RuntimeJsonValue],
        execution_id: str,
        filename: str,
        media_type: str,
        content: bytes,
        client_identifier: str,
    ) -> dict[str, Any]:
        version, manifest = await self._load(app_id)
        found = _find_action(manifest, action_id)
        if found is None:
            raise RuntimeActionNotFoundError()
        action, _ = found
        if action.payload.type != "document-upload":
            raise RuntimeActionNotFoundError()
        mappings = action.inputMappings or {}
        unknown = sorted(set(inputs) - set(mappings))
        if unknown:
            raise InvalidRuntimeInputError(
                details={
                    "issues": [
                        {
                            "path": f"inputs.{key}",
                            "message": "Input is not declared by this action.",
                        }
                        for key in unknown
                    ]
                }
            )
        if self._rag is None:
            from app.domain.errors import RagNotConfiguredError

            raise RagNotConfiguredError()
        return await self._rag.upload_document(
            version=version,
            action=action,
            inputs=inputs,
            execution_id=execution_id,
            filename=filename,
            media_type=media_type,
            content=content,
            client_identifier=f"{app_id}:{client_identifier}",
        )

    async def execute(
        self,
        app_id: str,
        action_id: str,
        *,
        inputs: dict[str, RuntimeJsonValue],
        execution_id: str,
        client_identifier: str = "unknown",
    ) -> dict[str, Any]:
        version, manifest = await self._load(app_id)
        found = _find_action(manifest, action_id)
        if found is None:
            raise RuntimeActionNotFoundError()
        action, graph = found
        mappings = action.inputMappings or {}
        if any(isinstance(expression, SessionExpression) for expression in mappings.values()):
            raise RuntimeAuthRequiredError()
        reserved = {"$previous"} if action.payload.type in _RAG_ACTION_TYPES else set()
        unknown = sorted(set(inputs) - set(mappings) - reserved)
        if unknown:
            raise InvalidRuntimeInputError(
                details={
                    "issues": [
                        {
                            "path": f"inputs.{key}",
                            "message": "Input is not declared by this action.",
                        }
                        for key in unknown
                    ]
                }
            )

        payload = action.payload
        if payload.type == "document-upload":
            raise InvalidRuntimeInputError(
                "Document Upload must use the bounded multipart upload endpoint."
            )
        if payload.type in _RAG_ACTION_TYPES:
            if self._rag is None:
                from app.domain.errors import RagNotConfiguredError

                raise RagNotConfiguredError()
            return await self._rag.execute(
                version=version,
                manifest=manifest,
                graph=graph,
                action=action,
                inputs=inputs,
                execution_id=execution_id,
                client_identifier=f"{app_id}:{client_identifier}",
            )
        if isinstance(payload, GetRecordsPayload):
            await self._declared_collection(version, manifest, payload.collectionId)
            records = await self._app_data.list_records(
                version.project_id,
                payload.collectionId,
                version.owner_id,
                scope=version.data_scope,
            )
            fields = _declared_field_ids(manifest, payload.collectionId)
            return {
                "records": [_record_json(_project_record(record, fields)) for record in records]
            }
        if isinstance(payload, GetRecordPayload):
            await self._declared_collection(version, manifest, payload.collectionId)
            record_id = _text(
                _primitive(inputs.get("$recordId", inputs.get("recordId", payload.recordId)))
            )
            record = await self._app_data.get_record(
                version.project_id,
                payload.collectionId,
                record_id,
                version.owner_id,
                scope=version.data_scope,
            )
            if record is None:
                raise AppDataNotFoundError("The record was not found.")
            fields = _declared_field_ids(manifest, payload.collectionId)
            return {"record": _record_json(_project_record(record, fields))}
        if isinstance(payload, InsertRecordPayload):
            collection = await self._declared_collection(version, manifest, payload.collectionId)
            values = _record_values(payload.values, inputs, collection)
            validate_record_values(collection, values)
            record = await self._app_data.create_record(
                version.project_id,
                payload.collectionId,
                version.owner_id,
                record_id=self._ids.new_id("record"),
                values=values,
                scope=version.data_scope,
            )
            return {"record": _record_json(record)}
        if isinstance(payload, UpdateRecordPayload):
            collection = await self._declared_collection(version, manifest, payload.collectionId)
            record_id = _text(_primitive(inputs.get("$recordId", payload.recordId)))
            values = _record_values(payload.values, inputs, collection)
            validate_record_values(collection, values)
            record = await self._app_data.update_record(
                version.project_id,
                payload.collectionId,
                record_id,
                version.owner_id,
                values=values,
                scope=version.data_scope,
            )
            return {"record": _record_json(record)}
        if isinstance(payload, DeleteRecordPayload):
            await self._declared_collection(version, manifest, payload.collectionId)
            record_id = _text(_primitive(inputs.get("$recordId", payload.recordId)))
            deleted = await self._app_data.delete_record(
                version.project_id,
                payload.collectionId,
                record_id,
                version.owner_id,
                scope=version.data_scope,
            )
            if not deleted:
                raise AppDataNotFoundError("The record was not found.")
            return {"deletedRecordId": record_id, "collectionId": payload.collectionId}
        if isinstance(payload, SendEmailPayload):
            to = _text(_primitive(inputs.get("to", payload.to))).strip()
            subject = _text(_primitive(inputs.get("subject", payload.subject))).strip()
            body = _text(_primitive(inputs.get("body", payload.body)))
            _validate_email(to, subject, body)
            result = await self._email.send(
                EmailMessage(
                    to=to,
                    subject=subject,
                    body=body,
                    idempotency_key=f"{app_id}:{action_id}:{execution_id}",
                )
            )
            return {"deliveryId": result.delivery_id}

        if payload.type.startswith(_UNSUPPORTED_PREFIXES):
            raise UnsupportedCapabilityError(
                details={"actionId": action_id, "actionType": payload.type}
            )
        raise UnsupportedCapabilityError(
            "This action belongs in the generated browser runtime.",
            details={"actionId": action_id, "actionType": payload.type},
        )

    async def _load(self, app_id: str) -> tuple[AppVersion, GeneratedAppManifest]:
        version = await self._versions.get(app_id)
        if version is None:
            raise RuntimeAppNotFoundError()
        project = await self._projects.get(version.project_id, version.owner_id)
        if project is None:
            raise RuntimeAppNotFoundError()
        return version, GeneratedAppManifest.model_validate(version.manifest)

    async def _declared_collection(
        self,
        version: AppVersion,
        manifest: GeneratedAppManifest,
        collection_id: str,
    ) -> DataCollection:
        if not any(item.id == collection_id for item in manifest.appData.collections):
            raise RuntimeCollectionNotFoundError()
        collection = await self._app_data.get_collection(
            version.project_id, collection_id, version.owner_id
        )
        if collection is None:
            raise RuntimeCollectionNotFoundError()
        return collection


def _find_action(
    manifest: GeneratedAppManifest, action_id: str
) -> tuple[ActionNode, LogicGraph] | None:
    for screen in manifest.project.screens:
        for graph in screen.logicGraphs:
            for node in graph.nodes:
                if isinstance(node, ActionNode) and node.id == action_id:
                    return node, graph
    return None


def _record_values(
    static: dict[str, str],
    inputs: dict[str, RuntimeJsonValue],
    collection: DataCollection,
) -> dict[str, DataValue]:
    fields = {field.id: field for field in collection.fields}
    values: dict[str, DataValue] = dict(static)
    for key, value in inputs.items():
        if key.startswith("$"):
            continue
        field = fields.get(key)
        if field is None:
            raise InvalidRuntimeInputError(
                details={
                    "issues": [
                        {
                            "path": f"inputs.{key}",
                            "message": "Field is not declared by this collection.",
                        }
                    ]
                }
            )
        values[key] = _coerce(_primitive(value), field.type)
    return values


def _coerce(value: DataValue, field_type: str) -> DataValue:
    if value is None:
        return None
    if field_type == "number":
        if isinstance(value, bool):
            return value
        try:
            parsed = float(value)
        except (TypeError, ValueError) as exc:
            raise InvalidRuntimeInputError("A number field received a non-number value.") from exc
        return int(parsed) if parsed.is_integer() else parsed
    if field_type == "boolean" and isinstance(value, str):
        if value.lower() in {"true", "1"}:
            return True
        if value.lower() in {"false", "0"}:
            return False
    return value


def _validate_email(to: str, subject: str, body: str) -> None:
    try:
        validate_email(to, check_deliverability=False)
    except EmailNotValidError as exc:
        raise InvalidRuntimeInputError("Enter a valid email recipient.") from exc
    if not subject or len(subject) > 200:
        raise InvalidRuntimeInputError("Email subjects must contain 1 to 200 characters.")
    if not body or len(body) > 20_000:
        raise InvalidRuntimeInputError("Email bodies must contain 1 to 20,000 characters.")


def _text(value: DataValue) -> str:
    return "" if value is None else str(value)


def _primitive(value: RuntimeJsonValue) -> DataValue:
    if isinstance(value, list | dict):
        raise InvalidRuntimeInputError("A project-data field received a structured value.")
    return value


def _record_json(record: DataRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "projectId": record.project_id,
        "collectionId": record.collection_id,
        "values": dict(record.values),
        "createdAt": record.created_at.isoformat(),
        "updatedAt": record.updated_at.isoformat(),
    }


def _declared_field_ids(manifest: GeneratedAppManifest, collection_id: str) -> set[str]:
    collection = next(item for item in manifest.appData.collections if item.id == collection_id)
    return {field.id for field in collection.fields}


def _project_record(record: DataRecord, field_ids: set[str]) -> DataRecord:
    return DataRecord(
        id=record.id,
        project_id=record.project_id,
        collection_id=record.collection_id,
        values={key: value for key, value in record.values.items() if key in field_ids},
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
