"""Vercel direct-upload deployment adapter."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import zipfile
from pathlib import PurePosixPath
from typing import Literal

import httpx

from app.application.ports.deployment_provider import (
    DeploymentSource,
    ProviderDeploymentStatus,
    ProviderSubmission,
)
from app.domain.entities.deployment import DeploymentEnvironment
from app.domain.errors import DeploymentProviderUnavailableError, DeploymentTimeoutError
from app.infrastructure.deployment.environment import runtime_environment_file

logger = logging.getLogger(__name__)


class VercelDeploymentProvider:
    name: Literal["vercel"] = "vercel"

    def __init__(
        self,
        *,
        token: str,
        team_id: str,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._team_id = team_id
        self._client = client or httpx.AsyncClient(
            base_url="https://api.vercel.com",
            timeout=timeout_seconds,
        )
        self._client.headers["Authorization"] = f"Bearer {token}"
        self._owns_client = client is None

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: DeploymentEnvironment,
        target_id: str | None,
    ) -> ProviderSubmission:
        files = _source_files(source)
        references: list[dict[str, object]] = []
        try:
            for path, content in files.items():
                digest = hashlib.sha1(content, usedforsecurity=False).hexdigest()
                response = await self._client.post(
                    "/v2/files",
                    params=_team_params(self._team_id),
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Content-Length": str(len(content)),
                        "x-vercel-digest": digest,
                    },
                    content=content,
                )
                response.raise_for_status()
                references.append({"file": str(path), "sha": digest, "size": len(content)})
            payload: dict[str, object] = {
                "name": _deployment_name(source.project_name, source.project_id),
                "files": references,
                "projectSettings": {
                    "framework": "vite",
                    "installCommand": "npm ci",
                    "buildCommand": "npm run build",
                    "outputDirectory": "dist",
                    "nodeVersion": "22.x",
                },
            }
            if target_id:
                payload["project"] = target_id
            if environment == "production":
                payload["target"] = "production"
            params = {**_team_params(self._team_id), "skipAutoDetectionConfirmation": "1"}
            response = await self._client.post("/v13/deployments", params=params, json=payload)
            if target_id and response.status_code == 404:
                # A stored Vercel project can be deleted out of band. Retrying
                # without it lets Vercel create a fresh project, which the
                # submission worker then stores as the new target.
                logger.warning("Stored Vercel project is unavailable; creating a new project")
                payload.pop("project", None)
                response = await self._client.post("/v13/deployments", params=params, json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise DeploymentTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            raise _provider_error(exc) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise DeploymentProviderUnavailableError() from exc
        deployment_id = data.get("id") if isinstance(data, dict) else None
        project_id = data.get("projectId") if isinstance(data, dict) else None
        if not isinstance(deployment_id, str) or not isinstance(project_id, str):
            raise DeploymentProviderUnavailableError()
        await self._disable_sso_protection(project_id)
        return ProviderSubmission(
            deployment_id=deployment_id,
            target_id=project_id,
            url=_https_url(data.get("url")),
        )

    async def _disable_sso_protection(self, project_id: str) -> None:
        """Make the project publicly reachable.

        Vercel protects newly created projects with its own login page by
        default, so a published Novy app would show that page instead of the
        generated site.
        """
        try:
            response = await self._client.patch(
                f"/v9/projects/{project_id}",
                params=_team_params(self._team_id),
                json={"ssoProtection": None},
            )
            response.raise_for_status()
        except (httpx.HTTPError, ValueError):
            logger.warning("Could not disable Vercel deployment protection", exc_info=True)

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: DeploymentEnvironment,
    ) -> ProviderDeploymentStatus:
        del environment
        try:
            response = await self._client.get(
                f"/v13/deployments/{deployment_id}", params=_team_params(self._team_id)
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise DeploymentTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return ProviderDeploymentStatus(
                    status="failed",
                    error_code="provider_project_missing",
                    error_message="The Vercel deployment or project no longer exists.",
                )
            raise _provider_error(exc) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise DeploymentProviderUnavailableError() from exc
        state = data.get("readyState") if isinstance(data, dict) else None
        if state == "READY":
            aliases = data.get("alias")
            alias = aliases[0] if isinstance(aliases, list) and aliases else None
            return ProviderDeploymentStatus(status="live", url=_https_url(alias or data.get("url")))
        if state in {"ERROR", "CANCELED", "BLOCKED"}:
            return ProviderDeploymentStatus(
                status="failed",
                error_code="provider_build_failed",
                error_message="Vercel could not complete this deployment.",
            )
        return ProviderDeploymentStatus(status="building", url=_https_url(data.get("url")))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


def _provider_error(exc: httpx.HTTPStatusError) -> DeploymentProviderUnavailableError:
    """Keep the provider's machine-readable reason without leaking credentials."""
    response = exc.response
    code: str | None = None
    message: str | None = None
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        error = body["error"]
        if isinstance(error.get("code"), str):
            code = error["code"]
        if isinstance(error.get("message"), str):
            message = error["message"]
    return DeploymentProviderUnavailableError(
        f"The deployment provider rejected the request ({code or 'http_error'}).",
        details={
            "provider": "vercel",
            "statusCode": response.status_code,
            "code": code,
            "message": message[:300] if message else None,
        },
    )


def _team_params(team_id: str) -> dict[str, str]:
    return {"teamId": team_id} if team_id else {}


def _deployment_name(project_name: str, project_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", project_name.lower()).strip("-")[:70] or "project"
    suffix = hashlib.sha1(project_id.encode(), usedforsecurity=False).hexdigest()[:8]
    return f"novy-{slug}-{suffix}"


def _source_files(source: DeploymentSource) -> dict[PurePosixPath, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(source.archive)) as archive:
            result: dict[PurePosixPath, bytes] = {}
            for member in archive.infolist():
                path = PurePosixPath(member.filename)
                if member.is_dir() or not path.parts or path.parts[0] != "generated-app":
                    continue
                relative = PurePosixPath(*path.parts[1:])
                if not relative.parts or any(
                    part in {"", ".", ".."} or "\\" in part or ":" in part
                    for part in relative.parts
                ):
                    raise DeploymentProviderUnavailableError()
                result[relative] = archive.read(member)
    except (zipfile.BadZipFile, OSError, KeyError) as exc:
        raise DeploymentProviderUnavailableError() from exc
    result[PurePosixPath(".env.production")] = runtime_environment_file(
        runtime_base_url=source.runtime_base_url,
        extra_headers=source.extra_runtime_headers,
    )
    result[PurePosixPath("vercel.json")] = _vercel_configuration()
    return result


def _vercel_configuration() -> bytes:
    """Route unknown paths to the SPA entry point.

    Vercel serves static files first and only then applies rewrites, so
    hashed assets keep working while direct React Router loads resolve to
    `index.html`.
    """
    return (
        json.dumps(
            {"rewrites": [{"source": "/(.*)", "destination": "/index.html"}]},
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _https_url(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value if value.startswith("https://") else f"https://{value}"
