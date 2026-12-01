"""Authenticated builder assistant routes."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Query, Request, Response

from app.application.ports.assistant_model import AssistantImage
from app.application.ports.rag import RagProfileRegistry
from app.application.use_cases.assistant import AssistantBuildMessage, AssistantService
from app.domain.entities.user import User
from app.domain.errors import (
    AppError,
    AssistantVisualReviewFailedError,
    PreconditionRequiredError,
    ValidationError,
)
from app.infrastructure.assistant.operations import (
    AssistantOperationMetric,
    AssistantOperationsRegistry,
)
from app.presentation.assistant_media import AssistantMediaLimits, decode_assistant_references
from app.presentation.content import require_json_content_type
from app.presentation.dependencies import (
    get_assistant_operations,
    get_assistant_service,
    get_current_builder,
    get_rag_profile_registry,
    get_read_assistant_service,
    rate_limit,
)
from app.presentation.routes.projects import project_response as build_project_response
from app.presentation.schemas.assistant import (
    AcceptAssistantProposalRequest,
    AssistantBuildMessageResponse,
    AssistantCapabilitiesResponse,
    AssistantCapabilityResponse,
    AssistantFeasibilityNoticeResponse,
    AssistantFeasibilityResponse,
    AssistantHelpRequest,
    AssistantHelpResponse,
    AssistantHelpSourceResponse,
    AssistantImageRequest,
    AssistantModelCapabilityResponse,
    AssistantOperationsResponse,
    AssistantPreview,
    AssistantPreviewRagProfile,
    AssistantProposalResponse,
    AssistantQualityResponse,
    AssistantReferenceLimitsResponse,
    AssistantRenderCaptureRequest,
    AssistantStageTraceResponse,
    AssistantVerificationIssueResponse,
    AssistantVerificationResponse,
    AssistantVerificationStageResponse,
    AssistantViewportResultResponse,
    AssistantVisualCaptureRequestResponse,
    AssistantVisualCategoryScoreResponse,
    AssistantVisualReviewRequest,
    AssistantVisualReviewResponseMetadata,
    GenerateAssistantProposalRequest,
)
from app.presentation.schemas.projects import ProjectResponse

router = APIRouter(tags=["assistant"])

AssistantServiceDep = Annotated[AssistantService, Depends(get_assistant_service)]
AssistantGenerationServiceDep = Annotated[
    AssistantService, Depends(get_read_assistant_service)
]
BuilderDep = Annotated[User, Depends(get_current_builder)]
AssistantOperationsDep = Annotated[
    AssistantOperationsRegistry, Depends(get_assistant_operations)
]


@router.post(
    "/projects/{project_id}/assistant/proposals",
    response_model=AssistantProposalResponse | AssistantBuildMessageResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def generate_proposal(
    project_id: str,
    body: GenerateAssistantProposalRequest,
    user: BuilderDep,
    service: AssistantGenerationServiceDep,
    request: Request,
    rag_profiles: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
    operations: AssistantOperationsDep,
    _: Annotated[None, Depends(rate_limit("assistant-generate", "assistant_generate_rate_limit"))],
) -> AssistantProposalResponse | AssistantBuildMessageResponse:
    if len(body.prompt) > request.app.state.settings.assistant_prompt_max_characters:
        raise ValidationError("The assistant request is too long.")
    images = _request_references(body, request)
    started = time.perf_counter()
    try:
        proposal = await service.generate(
            user.id,
            project_id=project_id,
            prompt=body.prompt,
            conversation=body.conversation,
            draft_blueprint=body.draftBlueprint,
            provider_id=body.providerId,
            model_id=body.modelId,
            images=images,
            view=body.view,
            quality_mode=body.qualityMode,
        )
    except AppError as exc:
        await _record_operation(
            operations,
            operation="generate",
            started=started,
            provider_id=body.providerId,
            model_id=body.modelId,
            quality_mode=body.qualityMode,
            images=images,
            success=False,
            error_code=exc.code,
        )
        raise
    await _record_operation(
        operations,
        operation="generate",
        started=started,
        provider_id=body.providerId,
        model_id=body.modelId,
        quality_mode=body.qualityMode,
        images=images,
        success=True,
        repair_count=(
            proposal.verification.repair_attempts
            if not isinstance(proposal, AssistantBuildMessage)
            else 0
        ),
        deterministic_issue_count=(
            len(proposal.verification.issues)
            if not isinstance(proposal, AssistantBuildMessage)
            else 0
        ),
    )
    if isinstance(proposal, AssistantBuildMessage):
        return AssistantBuildMessageResponse(message=proposal.message)
    return _proposal_response(proposal, rag_profiles)


@router.post(
    "/projects/{project_id}/assistant/proposals/{proposal_id}/visual-review",
    response_model=AssistantProposalResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def review_visual_proposal(
    project_id: str,
    proposal_id: str,
    body: AssistantVisualReviewRequest,
    user: BuilderDep,
    service: AssistantGenerationServiceDep,
    request: Request,
    rag_profiles: Annotated[RagProfileRegistry, Depends(get_rag_profile_registry)],
    operations: AssistantOperationsDep,
    _: Annotated[
        None,
        Depends(rate_limit("assistant-visual-review", "assistant_visual_review_rate_limit")),
    ],
) -> AssistantProposalResponse:
    settings = request.app.state.settings
    if not settings.assistant_design_pipeline_enabled:
        raise AssistantVisualReviewFailedError(
            "Visual review is not enabled on this server."
        )
    references = _request_references_for_review(body, request)
    captures = _request_visual_captures(body.captures, request)
    capture_images = [image for _, _, image in captures]
    started = time.perf_counter()
    try:
        proposal = await service.review_visual(
            user.id,
            project_id=project_id,
            proposal_id=proposal_id,
            base_revision=body.baseRevision,
            blueprint=body.blueprint,
            references=references,
            captures=captures,
            provider_id=body.providerId,
            model_id=body.modelId,
            quality_mode=body.qualityMode,
        )
    except AppError as exc:
        await _record_operation(
            operations,
            operation="visual-review",
            started=started,
            provider_id=body.providerId,
            model_id=body.modelId,
            quality_mode=body.qualityMode,
            images=[*references, *capture_images],
            success=False,
            error_code=exc.code,
        )
        raise
    await _record_operation(
        operations,
        operation="visual-review",
        started=started,
        provider_id=body.providerId,
        model_id=body.modelId,
        quality_mode=body.qualityMode,
        images=[*references, *capture_images],
        success=True,
        repair_count=proposal.verification.repair_attempts,
        deterministic_issue_count=len(proposal.verification.issues),
        visual_score=(proposal.visualReview.score if proposal.visualReview else None),
    )
    return _proposal_response(proposal, rag_profiles)


@router.post(
    "/projects/{project_id}/assistant/help",
    response_model=AssistantHelpResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def answer_help_question(
    project_id: str,
    body: AssistantHelpRequest,
    user: BuilderDep,
    service: AssistantServiceDep,
    operations: AssistantOperationsDep,
    request: Request,
    _: Annotated[None, Depends(rate_limit("assistant-help", "assistant_help_rate_limit"))],
) -> AssistantHelpResponse:
    if len(body.prompt) > request.app.state.settings.assistant_prompt_max_characters:
        raise ValidationError("The assistant request is too long.")
    answer = await service.help(
        user.id,
        project_id=project_id,
        prompt=body.prompt,
        conversation=body.conversation,
        provider_id=body.providerId,
        model_id=body.modelId,
        images=_request_references(body, request),
    )
    return AssistantHelpResponse(
        answer=answer.answer,
        insufficientContext=answer.insufficient_context,
        sources=[
            AssistantHelpSourceResponse(
                reference=source.reference,
                title=source.title,
                uri=source.uri,
                heading=source.heading,
                page=source.page,
            )
            for source in answer.sources
        ],
    )


@router.post(
    "/projects/{project_id}/assistant/proposals/{proposal_id}/accept",
    response_model=ProjectResponse,
    dependencies=[Depends(require_json_content_type)],
)
async def accept_proposal(
    project_id: str,
    proposal_id: str,
    body: AcceptAssistantProposalRequest,
    request: Request,
    response: Response,
    user: BuilderDep,
    service: AssistantServiceDep,
    operations: AssistantOperationsDep,
    _: Annotated[None, Depends(rate_limit("assistant-accept", "assistant_accept_rate_limit"))],
) -> ProjectResponse:
    if _expected_revision(request) != body.baseRevision:
        raise PreconditionRequiredError("If-Match must equal the proposal base revision.")
    started = time.perf_counter()
    try:
        project = await service.accept(
            user.id,
            project_id=project_id,
            proposal_id=proposal_id,
            base_revision=body.baseRevision,
            blueprint=body.blueprint,
        )
    except AppError as exc:
        await _record_operation(
            operations,
            operation="accept",
            started=started,
            provider_id=None,
            model_id=None,
            quality_mode=(
                "high-fidelity" if getattr(body.blueprint, "version", 1) == 2 else "standard"
            ),
            images=[],
            success=False,
            error_code=exc.code,
        )
        raise
    await _record_operation(
        operations,
        operation="accept",
        started=started,
        provider_id=None,
        model_id=None,
        quality_mode=(
            "high-fidelity" if getattr(body.blueprint, "version", 1) == 2 else "standard"
        ),
        images=[],
        success=True,
    )
    response.headers["ETag"] = f'"{project.revision}"'
    response.headers["Cache-Control"] = "no-store"
    return build_project_response(project)


@router.get("/assistant/capabilities", response_model=AssistantCapabilitiesResponse)
async def assistant_capabilities(
    request: Request,
    response: Response,
    user: BuilderDep,
    service: AssistantServiceDep,
    test_structured_output: Annotated[bool, Query(alias="testStructuredOutput")] = False,
    _: Annotated[None, Depends(rate_limit("assistant-probe", "assistant_probe_rate_limit"))] = None,
) -> AssistantCapabilitiesResponse:
    del user
    results = await service.capabilities(test_structured_output=test_structured_output)
    # Capabilities are a live probe result, not a cacheable document.
    response.headers["Cache-Control"] = "no-store"
    return AssistantCapabilitiesResponse(
        defaultProviderId=request.app.state.settings.assistant_provider,
        helpRetrievalAvailable=request.app.state.assistant_embedding_model is not None,
        designPipelineV2=request.app.state.settings.assistant_design_pipeline_enabled,
        visualReviewAvailable=request.app.state.settings.assistant_design_pipeline_enabled,
        qualityModes=["standard", "high-fidelity"],
        pipelineVersions={"project": 14, "manifest": 2, "layout": 2, "blueprint": 2, "critique": 1},
        rollout=request.app.state.settings.assistant_design_pipeline_rollout,
        legacyImagesAccepted=True,
        legacyV1AcceptanceSupported=True,
        referenceLimits=_reference_limits_response(request),
        providers=[
            AssistantCapabilityResponse(
                provider=result.provider,
                model=result.model,
                modelAvailable=result.model_available,
                structuredOutput=result.structured_output,
                imageInput=result.image_input,
                location=result.location,
                costWarning=result.cost_warning,
                defaultModelId=result.default_model_id,
                models=[
                    AssistantModelCapabilityResponse(
                        id=model.id,
                        name=model.name,
                        model=model.model,
                        available=model.available,
                        imageInput=model.image_input,
                        location=model.location,
                        costWarning=model.cost_warning,
                        usageNote=model.usage_note,
                        maxImages=_effective_max_images(request, model.max_images),
                    )
                    for model in result.models
                ],
                maxImages=_effective_max_images(request, result.max_images),
            )
            for result in results
        ],
    )


@router.get("/assistant/operations", response_model=AssistantOperationsResponse)
async def assistant_operations(
    response: Response,
    user: BuilderDep,
    operations: AssistantOperationsDep,
) -> AssistantOperationsResponse:
    """Return aggregate process-local metrics; never prompts or user content."""
    del user
    response.headers["Cache-Control"] = "no-store"
    return AssistantOperationsResponse(**(await operations.snapshot()).public_payload())


def _proposal_response(
    proposal: Any, rag_profiles: RagProfileRegistry
) -> AssistantProposalResponse:
    """Serialize one proposal for both generation and visual-review responses."""
    visual_review = proposal.visualReview
    return AssistantProposalResponse(
        id=proposal.id,
        projectId=proposal.project_id,
        baseRevision=proposal.base_revision,
        message=proposal.message,
        blueprint=proposal.blueprint,
        preview=AssistantPreview(
            schemaVersion=14,
            designSystem=proposal.compiled.document["designSystem"],
            screens=list(proposal.compiled.document.get("screens", [])),
            collections=[
                {
                    "id": collection.id,
                    "name": collection.name,
                    "fields": [
                        {
                            "id": field.id,
                            "key": field.key,
                            "label": field.label,
                            "type": field.type,
                            "required": field.required,
                        }
                        for field in collection.fields
                    ],
                }
                for collection in proposal.compiled.collections
            ],
            ragProfiles=_preview_rag_profiles(proposal.blueprint, rag_profiles),
            seedRecords=proposal.seedPreview,
        ),
        verification=AssistantVerificationResponse(
            passed=proposal.verification.passed,
            repairAttempts=proposal.verification.repair_attempts,
            stages=[
                AssistantVerificationStageResponse(
                    id=stage.id,
                    label=stage.label,
                    passed=stage.passed,
                )
                for stage in proposal.verification.stages
            ],
            viewports=[
                AssistantViewportResultResponse(
                    id=viewport.id,
                    width=viewport.width,
                    height=viewport.height,
                    passed=viewport.passed,
                )
                for viewport in proposal.verification.viewports
            ],
            issues=[
                AssistantVerificationIssueResponse(
                    code=issue.code,
                    message=issue.message,
                    stage=issue.stage,
                    viewport=issue.viewport,
                    screenId=issue.screen_id,
                    componentId=issue.component_id,
                )
                for issue in proposal.verification.issues
            ],
        ),
        seedRecordCount=proposal.seedRecordCount,
        seedExclusions=list(proposal.seedExclusions),
        deferredIntent=list(proposal.deferredIntent),
        qualityMode=proposal.qualityMode,
        stageTrace=[
            AssistantStageTraceResponse(
                id=stage.id,
                status=stage.status,
                attempts=stage.attempts,
                repaired=stage.repaired,
            )
            for stage in proposal.stageTrace
        ],
        feasibility=(
            AssistantFeasibilityResponse(
                status=proposal.feasibility.status,
                summary=proposal.feasibility.summary,
                predictedFidelity=proposal.feasibility.predictedFidelity,
                approximationCount=proposal.feasibility.approximationCount,
                unsupportedCount=proposal.feasibility.unsupportedCount,
                notices=[
                    AssistantFeasibilityNoticeResponse(
                        requirement=mapping.requirement,
                        impact=mapping.impact,
                        severity=mapping.severity,
                        safeAlternative=mapping.safeAlternative,
                    )
                    for mapping in proposal.feasibility.mappings
                    if mapping.classification != "direct"
                ][:10],
            )
            if proposal.feasibility is not None
            else None
        ),
        visualReview=(
            AssistantVisualReviewResponseMetadata(
                required=visual_review.required,
                status=visual_review.status,
                qualityStatus=visual_review.qualityStatus,
                captureRequests=[
                    AssistantVisualCaptureRequestResponse(
                        screenKey=item.screenKey, viewport=item.viewport
                    )
                    for item in visual_review.captureRequests
                ],
                score=visual_review.score,
                categoryScores=[
                    AssistantVisualCategoryScoreResponse(
                        category=item.category, score=item.score, note=item.note
                    )
                    for item in visual_review.categoryScores
                ],
                approximations=list(visual_review.approximations),
                summary=visual_review.summary,
            )
            if visual_review is not None
            else None
        ),
        quality=(
            AssistantQualityResponse(**proposal.quality.public_payload())
            if proposal.quality is not None
            else None
        ),
    )


def _preview_rag_profiles(
    blueprint: Any, registry: RagProfileRegistry
) -> list[AssistantPreviewRagProfile]:
    """Describe only the explicitly selected profiles; never expose credentials."""
    selected = {
        value
        for value in (
            getattr(blueprint.ragProfiles, "embedding", None),
            getattr(blueprint.ragProfiles, "chat", None),
            getattr(blueprint.ragProfiles, "vector", None),
            getattr(blueprint.ragProfiles, "memory", None),
            getattr(blueprint.ragProfiles, "reranking", None),
        )
        if isinstance(value, str) and value
    }
    return [
        AssistantPreviewRagProfile(
            id=profile.id,
            capability=profile.capability,
            location=profile.location,
            costWarning=profile.cost_warning,
            usageNote=profile.usage_note,
        )
        for profile in registry.list_profiles()
        if profile.id in selected
    ]


def _request_references(
    body: GenerateAssistantProposalRequest | AssistantHelpRequest,
    request: Request,
) -> list[AssistantImage]:
    settings = request.app.state.settings
    source: Sequence[AssistantImageRequest]
    if not settings.assistant_design_pipeline_enabled:
        if body.references:
            raise ValidationError("Multiple design references require the V2 assistant pipeline.")
        if not body.prompt.strip():
            raise ValidationError(
                "Prompt text is required while the V2 assistant pipeline is disabled."
            )
        source = body.images
        max_count = 1
        max_total_bytes = settings.assistant_image_max_bytes
        max_total_pixels = settings.assistant_reference_max_pixels
    else:
        source = body.references or body.images
        max_count = settings.assistant_reference_max_count
        max_total_bytes = settings.assistant_reference_max_total_bytes
        max_total_pixels = settings.assistant_reference_max_total_pixels
    return decode_assistant_references(
        source,
        limits=AssistantMediaLimits(
            max_count=max_count,
            max_bytes_each=settings.assistant_image_max_bytes,
            max_bytes_total=max_total_bytes,
            max_pixels_each=settings.assistant_reference_max_pixels,
            max_pixels_total=max_total_pixels,
        ),
    )


def _request_references_for_review(
    body: AssistantVisualReviewRequest,
    request: Request,
) -> list[AssistantImage]:
    """Revalidate the original references resent from browser memory."""
    settings = request.app.state.settings
    return decode_assistant_references(
        cast("list[AssistantImageRequest]", body.references or body.images),
        limits=AssistantMediaLimits(
            max_count=settings.assistant_reference_max_count,
            max_bytes_each=settings.assistant_image_max_bytes,
            max_bytes_total=settings.assistant_reference_max_total_bytes,
            max_pixels_each=settings.assistant_reference_max_pixels,
            max_pixels_total=settings.assistant_reference_max_total_pixels,
        ),
    )


def _request_visual_captures(
    requests: list[AssistantRenderCaptureRequest],
    request: Request,
) -> list[tuple[str, str, AssistantImage]]:
    """Revalidate memory-only render captures with server-derived limits."""
    settings = request.app.state.settings
    if len({item.order for item in requests}) != len(requests):
        raise ValidationError("Render capture order values must be unique.")
    decoded = decode_assistant_references(
        requests,
        limits=AssistantMediaLimits(
            max_count=len(requests),
            max_bytes_each=settings.assistant_image_max_bytes,
            max_bytes_total=settings.assistant_reference_max_total_bytes,
            max_pixels_each=settings.assistant_reference_max_pixels,
            max_pixels_total=settings.assistant_reference_max_total_pixels,
        ),
    )
    metadata = {item.order: (item.screenKey, item.viewport) for item in requests}
    return [
        (metadata[image.order][0], metadata[image.order][1], image)
        for image in sorted(decoded, key=lambda item: item.order)
    ]


def _effective_max_images(request: Request, provider_max: int) -> int:
    configured = request.app.state.settings.assistant_reference_max_count
    rollout_max = configured if request.app.state.settings.assistant_design_pipeline_enabled else 1
    return min(provider_max, rollout_max)


def _reference_limits_response(request: Request) -> AssistantReferenceLimitsResponse:
    settings = request.app.state.settings
    enabled = settings.assistant_design_pipeline_enabled
    return AssistantReferenceLimitsResponse(
        maxCount=settings.assistant_reference_max_count if enabled else 1,
        maxBytesEach=settings.assistant_image_max_bytes,
        maxBytesTotal=(
            settings.assistant_reference_max_total_bytes
            if enabled
            else settings.assistant_image_max_bytes
        ),
        maxPixelsEach=settings.assistant_reference_max_pixels,
        maxPixelsTotal=(
            settings.assistant_reference_max_total_pixels
            if enabled
            else settings.assistant_reference_max_pixels
        ),
    )


def _expected_revision(request: Request) -> int:
    header = request.headers.get("if-match")
    if header is None or not header.strip():
        raise PreconditionRequiredError()
    candidate = header.strip()
    if candidate.startswith("W/"):
        candidate = candidate[2:].strip()
    if candidate.startswith('"') and candidate.endswith('"'):
        candidate = candidate[1:-1]
    if not candidate.isdigit():
        raise PreconditionRequiredError("The If-Match header must contain the project revision.")
    return int(candidate)


async def _record_operation(
    registry: AssistantOperationsRegistry,
    *,
    operation: str,
    started: float,
    provider_id: str | None,
    model_id: str | None,
    quality_mode: str,
    images: list[AssistantImage],
    success: bool,
    error_code: str = "",
    repair_count: int = 0,
    deterministic_issue_count: int = 0,
    visual_score: int | None = None,
) -> None:
    """Record aggregate fields only. No names, prompts, OCR, media, or documents."""
    await registry.record(
        AssistantOperationMetric(
            operation=cast("Any", operation),
            success=success,
            duration_ms=round((time.perf_counter() - started) * 1_000),
            provider_id=provider_id or "default",
            model_id=model_id or "default",
            quality_mode=quality_mode,
            error_code=error_code,
            reference_count=len(images),
            reference_bytes=sum(len(image.data) for image in images),
            reference_pixels=sum(image.width * image.height for image in images),
            repair_count=repair_count,
            deterministic_issue_count=deterministic_issue_count,
            visual_score=visual_score,
        )
    )
