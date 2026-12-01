from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any
from uuid import UUID

import httpx
import pytest
from app.application.assistant.builder_skills import _DOCUMENT_CHAT_EXAMPLE
from app.application.assistant.compiler import CompiledCollection
from app.application.contracts.assistant_v2 import AppBlueprintV2
from app.application.ports.assistant_model import (
    AssistantCapabilityResult,
    AssistantImage,
    AssistantMessage,
    AssistantModelCapability,
)
from app.application.use_cases.assistant import _proposal_id
from app.domain.entities.assistant_knowledge import (
    AssistantKnowledgeChunk,
    AssistantKnowledgeSource,
)
from app.domain.entities.project import Project
from app.domain.entities.rag import RagProfile
from app.domain.errors import AssistantAcceptanceFailedError, AssistantProviderTimeoutError
from app.infrastructure.persistence.in_memory_assistant_knowledge import (
    InMemoryAssistantKnowledgeRepository,
)
from app.presentation.dependencies import get_rag_profile_registry
from fastapi import FastAPI
from PIL import Image

from tests.assistant_fixtures import (
    design_intent,
    reference_analysis,
    task_app_blueprint_json,
)
from tests.conftest import csrf_headers

API = "/api/v1"


def png_base64(*, size: tuple[int, int] = (4, 3), color: str = "white") -> str:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")


class StubAssistantModel:
    async def complete(
        self,
        messages: list[AssistantMessage],
        *,
        json_mode: bool,
        json_schema: dict[str, Any] | None = None,
        variation: int = 0,
        images: list[AssistantImage] | None = None,
        model_id: str | None = None,
    ) -> str:
        assert messages
        assert json_mode is True
        assert json_schema is not None
        properties = json_schema.get("properties")
        if isinstance(properties, dict) and "answer" in properties:
            return (
                '{"answer":"Autosave uses optimistic concurrency. [S1]",'
                '"citations":["S1"],"insufficientContext":false}'
            )
        if isinstance(properties, dict) and "referenceSummary" in properties:
            return json.dumps(reference_analysis(image_count=len(images or [])))
        if isinstance(properties, dict) and "projectArchetype" in properties:
            payload = json.loads(messages[-1].content)
            analysis = payload.get("referenceAnalysis")
            frames = analysis.get("frames", []) if isinstance(analysis, dict) else []
            frame_keys = [frame["key"] for frame in frames if isinstance(frame, dict)]
            return json.dumps(design_intent(frame_keys=frame_keys[:1]))
        return task_app_blueprint_json()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        return AssistantCapabilityResult(
            provider="ollama",
            model="test-model",
            model_available=True,
            structured_output=True if test_structured_output else None,
            image_input=True,
            max_images=6,
            models=(
                AssistantModelCapability(
                    id="test-model",
                    name="Test model",
                    model="test-model",
                    available=True,
                    image_input=True,
                    location="local",
                    cost_warning=False,
                    usage_note="test",
                    max_images=6,
                ),
            ),
        )


class TimeoutAssistantModel(StubAssistantModel):
    async def probe(self, *, test_structured_output: bool) -> AssistantCapabilityResult:
        del test_structured_output
        raise AssistantProviderTimeoutError()


class FailingAssistantAcceptance:
    async def accept(
        self,
        *,
        project_id: str,
        owner_id: UUID,
        expected_revision: int,
        document: dict[str, Any],
        collections: tuple[CompiledCollection, ...],
        seed_records: Any = None,
    ) -> Project:
        del project_id, owner_id, expected_revision, document, collections, seed_records
        raise AssistantAcceptanceFailedError()


class StubRagProfileRegistry:
    def list_profiles(self, capability: str | None = None) -> tuple[RagProfile, ...]:
        profiles = (
            RagProfile(
                id="ollama-embedding",
                name="Embeddings",
                capability="embedding",
                provider="ollama",
                models=("embed-model",),
                default_model="embed-model",
                location="local",
                cost_warning=False,
                usage_note="local",
                available=True,
            ),
            RagProfile(
                id="ollama-chat",
                name="Chat",
                capability="chat",
                provider="ollama",
                models=("chat-model",),
                default_model="chat-model",
                location="local",
                cost_warning=False,
                usage_note="local",
                available=True,
            ),
            RagProfile(
                id="postgres-vector",
                name="Vector",
                capability="vector",
                provider="postgresql",
                models=(),
                default_model=None,
                location="backend",
                cost_warning=False,
                usage_note="backend",
                available=True,
            ),
        )
        return tuple(
            profile
            for profile in profiles
            if capability is None or profile.capability == capability
        )


class DocumentChatModel(StubAssistantModel):
    async def complete(
        self,
        messages: list[AssistantMessage],
        *,
        json_mode: bool,
        json_schema: dict[str, Any] | None = None,
        variation: int = 0,
        images: list[AssistantImage] | None = None,
        model_id: str | None = None,
    ) -> str:
        del messages, json_mode, json_schema, variation, images, model_id
        return json.dumps(_DOCUMENT_CHAT_EXAMPLE)


async def authenticate(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "displayName": "Builder Name",
            "email": "assistant@example.com",
            "password": "Password1",
        },
    )
    assert response.status_code == 201, response.text


async def create_project(client: httpx.AsyncClient) -> dict:
    response = await client.post(
        f"{API}/projects",
        headers=csrf_headers(client),
        json={
            "name": "Tasks",
            "template": {
                "id": "template_blank",
                "name": "Blank",
                "description": "Empty",
                "screens": [
                    {
                        "id": "screen_home",
                        "name": "Home",
                        "path": "/",
                        "nodes": [],
                        "behaviors": [],
                        "logicGraphs": [],
                    }
                ],
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_generate_preview_then_atomically_accept(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.assistant_model = StubAssistantModel()
    await authenticate(client)
    project = await create_project(client)

    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build a task tracking app"},
    )
    assert generated.status_code == 200, generated.text
    proposal = generated.json()
    assert project["screens"] != proposal["preview"]["screens"]
    assert len(proposal["preview"]["screens"]) == 2
    assert len(proposal["preview"]["collections"]) == 1
    assert proposal["preview"]["designSystem"]["colors"]["primary"].startswith("#")
    assert proposal["verification"]["passed"] is True
    assert [viewport["id"] for viewport in proposal["verification"]["viewports"]] == [
        "mobile",
        "tablet",
        "desktop",
    ]
    assert proposal["feasibility"] is None

    unchanged = await client.get(f"{API}/projects/{project['id']}")
    assert unchanged.json()["revision"] == project["revision"]
    assert unchanged.json()["screens"] == project["screens"]

    accepted = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals/{proposal['id']}/accept",
        headers={
            **csrf_headers(client),
            "If-Match": f'"{proposal["baseRevision"]}"',
        },
        json={
            "baseRevision": proposal["baseRevision"],
            "blueprint": proposal["blueprint"],
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["revision"] == project["revision"] + 1
    assert len(accepted.json()["screens"]) == 2
    assert accepted.json()["designSystem"] == proposal["preview"]["designSystem"]

    snapshot = await client.get(f"{API}/projects/{project['id']}/app-data")
    assert snapshot.status_code == 200, snapshot.text
    assert [collection["name"] for collection in snapshot.json()["collections"]] == ["Tasks"]


@pytest.mark.asyncio
async def test_view_context_resolves_the_uncentered_button_on_the_current_screen(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    blueprint = {
        "version": 1,
        "summary": "A focused action screen.",
        "screens": [
            {
                "key": "home",
                "name": "Upload Document",
                "path": "/",
                "components": [
                    {"key": "heading", "type": "text", "text": "Upload", "level": "display"},
                    {"key": "open_chat", "type": "button", "label": "Open chat"},
                    {"key": "back", "type": "button", "label": "Back", "variant": "outline"},
                ],
                "workflows": [],
            }
        ],
    }

    class Model(StubAssistantModel):
        async def complete(self, *args: Any, **kwargs: Any) -> str:
            return json.dumps(blueprint)

    app.state.assistant_model = Model()
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Center the button for me",
            "view": {
                "screenId": "screen_upload",
                "screenName": "Upload Document",
                "screenPath": "/",
                "components": [
                    {
                        "key": "open_chat",
                        "type": "button",
                        "label": "Open chat",
                        "x": 24,
                        "y": 424,
                        "w": 200,
                        "h": 44,
                        "centeredHorizontally": False,
                        "centeredVertically": False,
                    },
                    {
                        "key": "back",
                        "type": "button",
                        "label": "Back",
                        "x": 95,
                        "y": 500,
                        "w": 200,
                        "h": 44,
                        "centeredHorizontally": True,
                        "centeredVertically": False,
                    },
                ],
                "selectedComponentKey": None,
            },
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["blueprint"]["designChanges"] == [
        {
            "type": "center-horizontal",
            "targetComponentKey": "open_chat",
            "value": "center",
        }
    ]
    assert "Open chat" in body["blueprint"]["summary"]
    assert "Which" not in body["blueprint"]["summary"]


@pytest.mark.asyncio
async def test_ambiguous_design_request_asks_which_component_to_change(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class CountingModel(StubAssistantModel):
        calls = 0

        async def complete(self, *args: Any, **kwargs: Any) -> str:
            self.calls += 1
            return await super().complete(*args, **kwargs)

    model = CountingModel()
    app.state.assistant_model = model
    await authenticate(client)
    project = await create_project(client)
    document = project["screens"]
    document[0]["nodes"] = [
        {
            "id": "button_1",
            "type": "button",
            "x": 24,
            "y": 24,
            "w": 200,
            "h": 44,
            "props": {"label": "Continue", "variant": "solid"},
        }
    ]
    saved = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**csrf_headers(client), "If-Match": f'"{project["revision"]}"'},
        json={"schemaVersion": 14, "screens": document},
    )
    assert saved.status_code == 200, saved.text

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": (
                "Can you redesign this and make it aesthetically minimalist. Also center it."
            )
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["kind"] == "message"
    assert "Which component should I change?" in response.json()["message"]
    assert model.calls == 0


@pytest.mark.asyncio
async def test_proposal_uses_the_flat_generation_schema(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    captured: dict[str, Any] = {}

    class CapturingModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            captured["schema"] = json_schema
            captured["variation"] = variation
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    app.state.assistant_model = CapturingModel()
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build tasks"},
    )

    assert response.status_code == 200, response.text
    schema = captured["schema"]
    assert isinstance(schema, dict)
    # The generation schema is flat so the model chooses the discriminator
    # itself; the strict contract stays the validation authority.
    items = schema["properties"]["screens"]["items"]["properties"]["components"]["items"]
    assert items["properties"]["type"]["enum"][0] == "text"
    assert "oneOf" not in items
    layout = schema["properties"]["screens"]["items"]["properties"]["layout"]["items"]
    assert layout["properties"]["kind"]["enum"] == ["group", "component"]
    assert len(str(schema)) < 100_000


@pytest.mark.asyncio
async def test_proposal_uses_explicit_provider_and_validated_image(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    captured: dict[str, object] = {}

    class ImageModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            captured["images"] = images
            captured["model_id"] = model_id
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    image_model = ImageModel()
    app.state.assistant_model = image_model
    app.state.assistant_models = {"opencode": image_model}
    await authenticate(client)
    project = await create_project(client)
    png = png_base64()

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Build from this layout",
            "providerId": "opencode",
            "modelId": "gpt-6.1-terra",
            "images": [{"name": "layout.png", "mimeType": "image/png", "contentBase64": png}],
        },
    )

    assert response.status_code == 200, response.text
    images = captured["images"]
    assert isinstance(images, list)
    assert images[0].name == "layout.png"
    assert images[0].data.startswith(b"\x89PNG")
    assert (images[0].width, images[0].height) == (4, 3)
    assert captured["model_id"] == "gpt-6.1-terra"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"prompt": "   "},
        {
            "prompt": "Build this",
            "images": [
                {"name": "legacy.png", "mimeType": "image/png", "contentBase64": "AAAA"}
            ],
            "references": [
                {
                    "name": "reference.png",
                    "mimeType": "image/png",
                    "contentBase64": "AAAA",
                    "role": "design-reference",
                    "order": 0,
                }
            ],
        },
        {
            "references": [
                {
                    "name": "one.png",
                    "mimeType": "image/png",
                    "contentBase64": "AAAA",
                    "role": "design-reference",
                    "order": 0,
                },
                {
                    "name": "two.png",
                    "mimeType": "image/png",
                    "contentBase64": "AAAA",
                    "role": "mobile-reference",
                    "order": 0,
                },
            ]
        },
    ],
)
async def test_proposal_request_contract_rejects_invalid_input_combinations(
    client: httpx.AsyncClient,
    app: FastAPI,
    payload: dict[str, Any],
) -> None:
    class CountingModel(StubAssistantModel):
        calls = 0

        async def complete(self, *args: Any, **kwargs: Any) -> str:
            self.calls += 1
            return await super().complete(*args, **kwargs)

    model = CountingModel()
    app.state.assistant_model = model
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json=payload,
    )

    assert response.status_code == 422
    assert model.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {
            "references": [
                {
                    "name": "reference.png",
                    "mimeType": "image/png",
                    "contentBase64": "AAAA",
                    "role": "design-reference",
                    "order": 0,
                }
            ]
        },
        {
            "images": [
                {
                    "name": "legacy.png",
                    "mimeType": "image/png",
                    "contentBase64": "AAAA",
                }
            ]
        },
    ],
)
async def test_disabled_v2_rejects_references_and_image_only_before_provider_call(
    client: httpx.AsyncClient,
    app: FastAPI,
    payload: dict[str, Any],
) -> None:
    class CountingModel(StubAssistantModel):
        calls = 0

        async def complete(self, *args: Any, **kwargs: Any) -> str:
            self.calls += 1
            return await super().complete(*args, **kwargs)

    model = CountingModel()
    app.state.assistant_model = model
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json=payload,
    )

    assert response.status_code == 422
    assert model.calls == 0


@pytest.mark.asyncio
async def test_v2_accepts_image_only_references_in_canonical_order_without_persisting_media(
    client: httpx.AsyncClient,
    app: FastAPI,
    caplog: pytest.LogCaptureFixture,
) -> None:
    captured: dict[str, object] = {}

    class ReferenceModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            captured.setdefault("calls", []).append(
                {"messages": messages, "images": images, "schema": json_schema}
            )
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    model = ReferenceModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)
    desktop = png_base64(color="blue")
    mobile = png_base64(size=(3, 5), color="red")

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "",
            "providerId": "opencode",
            "references": [
                {
                    "name": "desktop.png",
                    "mimeType": "image/png",
                    "contentBase64": desktop,
                    "role": "desktop-reference",
                    "order": 1,
                },
                {
                    "name": "mobile.png",
                    "mimeType": "image/png",
                    "contentBase64": mobile,
                    "role": "mobile-reference",
                    "order": 0,
                },
            ],
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["feasibility"]["status"] == "approximate"
    assert response.json()["feasibility"]["predictedFidelity"] < 100
    assert response.json()["feasibility"]["notices"]
    calls = captured["calls"]
    assert isinstance(calls, list)
    assert len(calls) == 3
    images = calls[0]["images"]
    assert isinstance(images, list)
    assert [(item.name, item.role, item.order) for item in images] == [
        ("mobile.png", "mobile-reference", 0),
        ("desktop.png", "desktop-reference", 1),
    ]
    assert [(item.width, item.height) for item in images] == [(3, 5), (4, 3)]
    assert calls[1]["images"] == []
    assert calls[2]["images"] == []
    messages = calls[2]["messages"]
    assert isinstance(messages, list)
    assert any("attached design references" in message.content for message in messages)
    serialized = response.text
    assert desktop not in serialized
    assert mobile not in serialized
    persisted = await client.get(f"{API}/projects/{project['id']}")
    assert desktop not in persisted.text
    assert mobile not in persisted.text

    text_and_references = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Use these layouts for a responsive task app",
            "references": [
                {
                    "name": "mobile.png",
                    "mimeType": "image/png",
                    "contentBase64": mobile,
                    "role": "mobile-reference",
                    "order": 0,
                },
                {
                    "name": "desktop.png",
                    "mimeType": "image/png",
                    "contentBase64": desktop,
                    "role": "desktop-reference",
                    "order": 1,
                },
            ],
        },
    )
    assert text_and_references.status_code == 200, text_and_references.text
    assert desktop not in caplog.text
    assert mobile not in caplog.text


@pytest.mark.asyncio
async def test_v2_reference_count_limit_prevents_provider_call(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class CountingModel(StubAssistantModel):
        calls = 0

        async def complete(self, *args: Any, **kwargs: Any) -> str:
            self.calls += 1
            return await super().complete(*args, **kwargs)

    model = CountingModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    await authenticate(client)
    project = await create_project(client)
    png = png_base64()

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "references": [
                {
                    "name": f"reference-{index}.png",
                    "mimeType": "image/png",
                    "contentBase64": png,
                    "role": "design-reference",
                    "order": index,
                }
                for index in range(7)
            ]
        },
    )

    assert response.status_code == 422
    assert model.calls == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("setting", "limit", "reference_count"),
    [
        ("assistant_image_max_bytes", 10, 1),
        ("assistant_reference_max_total_bytes", 100, 2),
        ("assistant_reference_max_pixels", 11, 1),
        ("assistant_reference_max_total_pixels", 20, 2),
    ],
)
async def test_v2_reference_byte_and_pixel_limits_prevent_provider_calls(
    client: httpx.AsyncClient,
    app: FastAPI,
    setting: str,
    limit: int,
    reference_count: int,
) -> None:
    class CountingModel(StubAssistantModel):
        calls = 0

        async def complete(self, *args: Any, **kwargs: Any) -> str:
            self.calls += 1
            return await super().complete(*args, **kwargs)

    model = CountingModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    setattr(app.state.settings, setting, limit)
    app.state.assistant_model = model
    await authenticate(client)
    project = await create_project(client)
    png = png_base64()

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "references": [
                {
                    "name": f"reference-{index}.png",
                    "mimeType": "image/png",
                    "contentBase64": png,
                    "role": "design-reference",
                    "order": index,
                }
                for index in range(reference_count)
            ]
        },
    )

    assert response.status_code == 422
    assert model.calls == 0


@pytest.mark.asyncio
async def test_v2_maps_invalid_reference_analysis_to_a_stage_specific_safe_error(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class InvalidAnalysisModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            if "referenceSummary" in properties:
                return "{}"
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    model = InvalidAnalysisModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.settings.assistant_design_stage_max_repair_attempts = 0
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "references": [
                {
                    "name": "reference.png",
                    "mimeType": "image/png",
                    "contentBase64": png_base64(),
                    "role": "design-reference",
                    "order": 0,
                }
            ]
        },
    )

    assert response.status_code == 502
    error = response.json()["error"]
    assert error["code"] == "invalid_assistant_response"
    assert error["message"] == (
        "The selected assistant model returned invalid reference-analysis data."
    )
    assert error["details"]["stage"] == "reference-analysis"
    assert error["details"]["issues"]
    assert error["requestId"]


@pytest.mark.asyncio
async def test_v2_blocks_primary_unsupported_capability_before_blueprint_call(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class MapIntentModel(StubAssistantModel):
        def __init__(self) -> None:
            super().__init__()
            self.stages: list[str] = []

        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            stage = "intent" if "projectArchetype" in properties else "blueprint"
            self.stages.append(stage)
            result = await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )
            if stage == "intent":
                payload = json.loads(result)
                payload["screens"][0]["regions"][0]["role"] = "primary interactive map"
                return json.dumps(payload)
            return result

    model = MapIntentModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build an interactive store map", "providerId": "opencode"},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "assistant_feasibility_blocked"
    assert "no app proposal was generated" in error["message"]
    assert error["details"]["predictedFidelity"] < 100
    assert error["details"]["issues"][0]["requirementId"].endswith("-map")
    assert model.stages == ["intent"]


@pytest.mark.asyncio
async def test_high_fidelity_quality_mode_returns_traceable_stages(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class HighFidelityModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            if "projectArchetype" in properties:
                return json.dumps(design_intent())
            if "designSystem" in properties:
                return json.dumps(json.loads(messages[-1].content)["baseline"])
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    model = HighFidelityModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Build a task app",
            "providerId": "opencode",
            "qualityMode": "high-fidelity",
        },
    )
    assert generated.status_code == 200, generated.text
    proposal = generated.json()
    assert proposal["qualityMode"] == "high-fidelity"
    assert proposal["blueprint"]["version"] == 2
    assert [stage["id"] for stage in proposal["stageTrace"]] == [
        "reference-analysis",
        "design-intent",
        "feasibility",
        "blueprint",
        "v2-blueprint",
    ]
    assert proposal["stageTrace"][0]["status"] == "skipped"
    assert all(
        set(stage) == {"id", "status", "attempts", "repaired"}
        for stage in proposal["stageTrace"]
    )


@pytest.mark.asyncio
async def test_high_fidelity_bounds_long_model_summary_without_500(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    long_summary = (
        "A focused three-screen task manager. "
        + "Detailed responsive behavior and compact navigation requirements. " * 8
    )

    class LongSummaryModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            if "projectArchetype" in properties:
                intent = design_intent()
                intent["summary"] = long_summary
                prototype = intent["screens"][0]
                intent["screens"] = []
                for key in ("create", "home"):
                    screen = json.loads(json.dumps(prototype))
                    screen["key"] = key
                    intent["screens"].append(screen)
                return json.dumps(intent)
            if "designSystem" in properties:
                return json.dumps(json.loads(messages[-1].content)["baseline"])
            payload = json.loads(
                await super().complete(
                    messages,
                    json_mode=json_mode,
                    json_schema=json_schema,
                    variation=variation,
                    images=images,
                    model_id=model_id,
                )
            )
            payload["summary"] = long_summary
            return json.dumps(payload)

    model = LongSummaryModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Build a three-screen task manager",
            "providerId": "opencode",
            "qualityMode": "high-fidelity",
        },
    )

    assert response.status_code == 200, response.text
    assert len(response.json()["blueprint"]["summary"]) <= 200
    assert len(response.json()["blueprint"]["designSystem"]["rationale"]) <= 200
    blueprint = response.json()["blueprint"]
    assert [item["key"] for item in blueprint["screenIntents"]] == [
        screen["key"] for screen in blueprint["screens"]
    ]
    assert blueprint["summary"].startswith("A focused three-screen task manager.")
    assert long_summary not in response.text


@pytest.mark.asyncio
async def test_visual_review_route_replaces_draft_with_verified_result(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class BaselineVisualModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            if "projectArchetype" in properties:
                return json.dumps(design_intent())
            if "designSystem" in properties:
                return json.dumps(json.loads(messages[-1].content)["baseline"])
            if "categoryScores" in properties:
                assert images is not None
                assert len(images) == 7
                assert [image.role for image in images[:1]] == ["design-reference"]
                assert all(image.role == "render-capture" for image in images[1:])
                return json.dumps({
                    "version": 1,
                    "status": "approximate",
                    "overallScore": 82,
                    "categoryScores": [
                        {"category": "layout", "score": 84, "note": "Close."},
                    ],
                    "approximations": ["Icon set approximated."],
                    "issues": [],
                    "summary": "The render closely matches the reference.",
                })
            return await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )

    model = BaselineVisualModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Build a task app",
            "providerId": "opencode",
            "qualityMode": "high-fidelity",
        },
    )
    assert generated.status_code == 200, generated.text
    proposal = generated.json()
    assert proposal["visualReview"]["status"] == "pending"
    requests = proposal["visualReview"]["captureRequests"]
    assert len(requests) == 6

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals/{proposal['id']}/visual-review",
        headers=csrf_headers(client),
        json={
            "baseRevision": proposal["baseRevision"],
            "blueprint": proposal["blueprint"],
            "providerId": "opencode",
            "qualityMode": "high-fidelity",
            "references": [
                {
                    "name": "reference.png",
                    "mimeType": "image/png",
                    "contentBase64": png_base64(),
                    "role": "design-reference",
                    "order": 0,
                }
            ],
            "captures": [
                {
                    "name": f"{item['screenKey']}_{item['viewport']}.png",
                    "mimeType": "image/png",
                    "contentBase64": png_base64(),
                    "screenKey": item["screenKey"],
                    "viewport": item["viewport"],
                    "order": index,
                }
                for index, item in enumerate(requests)
            ],
        },
    )
    assert response.status_code == 200, response.text
    reviewed = response.json()
    assert reviewed["visualReview"]["status"] == "reviewed"
    assert reviewed["visualReview"]["qualityStatus"] == "reviewed"
    assert reviewed["visualReview"]["score"] == 82
    assert reviewed["verification"]["passed"] is True
    assert "contentBase64" not in response.text
    assert reviewed["blueprint"]["version"] == 2


@pytest.mark.asyncio
async def test_v2_proposal_exposes_blueprint_and_accepts_with_v2_contract(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    class StagedModel(StubAssistantModel):
        async def complete(
            self,
            messages: list[AssistantMessage],
            *,
            json_mode: bool,
            json_schema: dict[str, Any] | None = None,
            variation: int = 0,
            images: list[AssistantImage] | None = None,
            model_id: str | None = None,
        ) -> str:
            properties = json_schema.get("properties", {}) if json_schema else {}
            if "projectArchetype" in properties:
                return json.dumps(design_intent())
            result = await super().complete(
                messages,
                json_mode=json_mode,
                json_schema=json_schema,
                variation=variation,
                images=images,
                model_id=model_id,
            )
            return result

    model = StagedModel()
    app.state.settings.assistant_design_pipeline_v2 = True
    app.state.assistant_model = model
    app.state.assistant_models = {"opencode": model}
    await authenticate(client)
    project = await create_project(client)

    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build a task app", "providerId": "opencode"},
    )
    assert generated.status_code == 200, generated.text
    proposal = generated.json()
    assert proposal["blueprint"]["version"] == 2
    assert set(proposal["blueprint"]["screenIntents"][0]) >= {
        "key",
        "layoutGroups",
        "placements",
        "repeatedRows",
        "textBindings",
    }
    assert proposal["blueprint"]["designSystem"]["lightPalette"]["primary"] == "#111111"
    assert proposal["seedRecordCount"] == 0
    assert proposal["seedExclusions"] == []
    assert "designSystemIntent" not in proposal["blueprint"]

    blueprint = proposal["blueprint"]
    blueprint["seedRecords"] = {
        "tasks": [{"values": {"title": "Plan the week", "done": False}}]
    }
    seeded_id = _proposal_id(
        project["id"],
        proposal["baseRevision"],
        AppBlueprintV2.model_validate(blueprint),
    )
    accepted = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals/{seeded_id}/accept",
        headers={
            **csrf_headers(client),
            "If-Match": f'"{proposal["baseRevision"]}"',
        },
        json={
            "baseRevision": proposal["baseRevision"],
            "blueprint": blueprint,
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["revision"] == project["revision"] + 1

    snapshot = await client.get(f"{API}/projects/{project['id']}/app-data")
    assert snapshot.status_code == 200, snapshot.text
    records = [
        record
        for values in snapshot.json()["recordsByCollection"].values()
        for record in values
    ]
    assert len(records) == 1
    assert records[0]["values"] == {"title": "Plan the week", "done": False}
    assert records[0]["id"].startswith("assistant_record_")


@pytest.mark.asyncio
async def test_proposal_rejects_mismatched_image_media_type(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={
            "prompt": "Build from this layout",
            "images": [
                {
                    "name": "layout.png",
                    "mimeType": "image/png",
                    "contentBase64": base64.b64encode(b"not a png").decode("ascii"),
                }
            ],
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_accept_rejects_stale_revision(client: httpx.AsyncClient, app: FastAPI) -> None:
    app.state.assistant_model = StubAssistantModel()
    await authenticate(client)
    project = await create_project(client)
    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build tasks"},
    )
    proposal = generated.json()

    saved = await client.put(
        f"{API}/projects/{project['id']}/document",
        headers={**csrf_headers(client), "If-Match": f'"{project["revision"]}"'},
        json={"schemaVersion": 13, "screens": project["screens"]},
    )
    assert saved.status_code == 200

    accepted = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals/{proposal['id']}/accept",
        headers={
            **csrf_headers(client),
            "If-Match": f'"{proposal["baseRevision"]}"',
        },
        json={
            "baseRevision": proposal["baseRevision"],
            "blueprint": proposal["blueprint"],
        },
    )
    assert accepted.status_code == 409
    assert accepted.json()["error"]["code"] == "stale_revision"

    snapshot = await client.get(f"{API}/projects/{project['id']}/app-data")
    assert snapshot.json()["collections"] == []


@pytest.mark.asyncio
async def test_assistant_operations_exposes_aggregate_content_free_metrics(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    unauthenticated = await client.get(f"{API}/assistant/operations")
    assert unauthenticated.status_code == 401

    app.state.assistant_model = StubAssistantModel()
    await authenticate(client)
    project = await create_project(client)
    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build tasks"},
    )
    assert generated.status_code == 200, generated.text

    response = await client.get(f"{API}/assistant/operations")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    payload = response.json()
    assert payload["total"] == 1
    assert payload["byOperation"] == {"generate": 1}
    assert payload["contentFieldsRecorded"] is False
    assert "Build tasks" not in response.text
    assert "blueprint" not in response.text.lower()


@pytest.mark.asyncio
async def test_accept_returns_stable_error_when_persistence_fails(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.assistant_model = StubAssistantModel()
    app.state.assistant_acceptance = FailingAssistantAcceptance()
    await authenticate(client)
    project = await create_project(client)
    generated = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "Build tasks"},
    )
    proposal = generated.json()

    accepted = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals/{proposal['id']}/accept",
        headers={
            **csrf_headers(client),
            "If-Match": f'"{proposal["baseRevision"]}"',
        },
        json={
            "baseRevision": proposal["baseRevision"],
            "blueprint": proposal["blueprint"],
        },
    )

    assert accepted.status_code == 500
    assert accepted.json()["error"]["code"] == "assistant_acceptance_failed"
    assert accepted.json()["error"]["requestId"]
    unchanged = await client.get(f"{API}/projects/{project['id']}")
    assert unchanged.json()["revision"] == project["revision"]


@pytest.mark.asyncio
async def test_help_returns_only_grounded_citations(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    model = StubAssistantModel()
    app.state.assistant_model = model
    app.state.assistant_embedding_model = model
    knowledge = InMemoryAssistantKnowledgeRepository()
    source = AssistantKnowledgeSource(
        id="source_1",
        title="PD6 traceability",
        uri="novy-web/docs/pd6-traceability.md",
        content_hash="source_hash",
    )
    await knowledge.replace_source(
        source,
        [
            AssistantKnowledgeChunk(
                id="chunk_1",
                source_id=source.id,
                source_title=source.title,
                source_uri=source.uri,
                ordinal=0,
                heading="Persistence",
                page=None,
                content="Project autosave uses optimistic concurrency and a revision precondition.",
                content_hash="chunk_hash",
                embedding_model="embeddinggemma-2:270m-q8_0-text",
                embedding=(1.0, 0.0),
            )
        ],
    )
    app.state.assistant_knowledge_repository = knowledge
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/help",
        headers=csrf_headers(client),
        json={"prompt": "How does autosave work?", "conversation": []},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "answer": "Autosave uses optimistic concurrency. [S1]",
        "insufficientContext": False,
        "sources": [
            {
                "reference": "S1",
                "title": "PD6 traceability",
                "uri": "novy-web/docs/pd6-traceability.md",
                "heading": "Persistence",
                "page": None,
            }
        ],
    }


@pytest.mark.asyncio
async def test_build_greeting_returns_message_without_generating_proposal(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/proposals",
        headers=csrf_headers(client),
        json={"prompt": "hi", "conversation": []},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "kind": "message",
        "message": (
            "Hi! I'm Novy's AI assistant. I can build, check, repair, and refine responsive web "
            "app proposals or answer "
            "questions grounded in indexed Novy documentation."
        ),
    }


@pytest.mark.asyncio
async def test_capabilities_survives_a_timing_out_provider(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    healthy = StubAssistantModel()
    # get_assistant_models() layers the legacy default model over the registry,
    # so the configured default provider (opencode) must be the failing one here.
    app.state.assistant_model = TimeoutAssistantModel()
    app.state.assistant_models = {"ollama": healthy}
    await authenticate(client)

    response = await client.get(f"{API}/assistant/capabilities")

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    by_provider = {provider["provider"]: provider for provider in body["providers"]}
    assert set(by_provider) == {"opencode", "ollama"}
    assert by_provider["opencode"]["modelAvailable"] is False
    assert by_provider["ollama"]["modelAvailable"] is True
    assert by_provider["ollama"]["maxImages"] == 1
    assert by_provider["ollama"]["models"][0]["maxImages"] == 1
    assert body["defaultProviderId"]
    assert body["designPipelineV2"] is False
    assert body["referenceLimits"] == {
        "maxCount": 1,
        "maxBytesEach": 3_145_728,
        "maxBytesTotal": 3_145_728,
        "maxPixelsEach": 16_000_000,
        "maxPixelsTotal": 16_000_000,
    }

    app.state.settings.assistant_design_pipeline_v2 = True
    enabled = await client.get(f"{API}/assistant/capabilities")
    assert enabled.status_code == 200, enabled.text
    enabled_body = enabled.json()
    enabled_by_provider = {
        provider["provider"]: provider for provider in enabled_body["providers"]
    }
    assert enabled_body["designPipelineV2"] is True
    assert enabled_body["referenceLimits"]["maxCount"] == 6
    assert enabled_by_provider["ollama"]["maxImages"] == 6


@pytest.mark.asyncio
async def test_help_answers_identity_without_model_or_knowledge(
    client: httpx.AsyncClient,
) -> None:
    await authenticate(client)
    project = await create_project(client)

    response = await client.post(
        f"{API}/projects/{project['id']}/assistant/help",
        headers=csrf_headers(client),
        json={"prompt": "Hi, who are you?", "conversation": []},
    )

    assert response.status_code == 200, response.text
    assert response.json()["insufficientContext"] is False
    assert response.json()["sources"] == []
    assert "Novy's AI assistant" in response.json()["answer"]


@pytest.mark.asyncio
async def test_document_chat_proposal_previews_and_accepts_full_rag_app(
    client: httpx.AsyncClient,
    app: FastAPI,
) -> None:
    app.state.assistant_model = DocumentChatModel()
    app.dependency_overrides[get_rag_profile_registry] = lambda: StubRagProfileRegistry()
    try:
        await authenticate(client)
        project = await create_project(client)

        generated = await client.post(
            f"{API}/projects/{project['id']}/assistant/proposals",
            headers=csrf_headers(client),
            json={"prompt": "Make a chat with a document app"},
        )
        assert generated.status_code == 200, generated.text
        proposal = generated.json()
        assert proposal["verification"]["passed"] is True
        assert proposal["blueprint"]["ragProfiles"]["chat"] == "ollama-chat"
        preview_profiles = {
            profile["id"]: profile for profile in proposal["preview"]["ragProfiles"]
        }
        assert set(preview_profiles) == {"ollama-embedding", "ollama-chat", "postgres-vector"}
        assert preview_profiles["ollama-chat"]["location"] == "local"
        assert preview_profiles["ollama-chat"]["costWarning"] is False
        node_types = {
            node["type"] for screen in proposal["preview"]["screens"] for node in screen["nodes"]
        }
        assert {"file-input", "chat"} <= node_types

        accepted = await client.post(
            f"{API}/projects/{project['id']}/assistant/proposals/{proposal['id']}/accept",
            headers={
                **csrf_headers(client),
                "If-Match": f'"{proposal["baseRevision"]}"',
            },
            json={
                "baseRevision": proposal["baseRevision"],
                "blueprint": proposal["blueprint"],
            },
        )
        assert accepted.status_code == 200, accepted.text
        saved_types = {
            node["type"] for screen in accepted.json()["screens"] for node in screen["nodes"]
        }
        assert {"file-input", "chat"} <= saved_types
    finally:
        app.dependency_overrides.pop(get_rag_profile_registry, None)
