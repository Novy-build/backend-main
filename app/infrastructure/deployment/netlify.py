"""Netlify prebuilt static-site deployment adapter."""

from __future__ import annotations

import hashlib
import io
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
from app.application.ports.static_site_builder import StaticSiteBuilder
from app.domain.entities.deployment import DeploymentEnvironment
from app.domain.errors import DeploymentProviderUnavailableError, DeploymentTimeoutError


class NetlifyDeploymentProvider:
    name: Literal["netlify"] = "netlify"

    def __init__(
        self,
        *,
        token: str,
        timeout_seconds: float,
        builder: StaticSiteBuilder,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._builder = builder
        self._client = client or httpx.AsyncClient(
            base_url="https://api.netlify.com/api/v1",
            timeout=timeout_seconds,
        )
        self._client.headers["Authorization"] = f"Bearer {token}"
        self._client.headers["User-Agent"] = "Novy deployment service"
        self._owns_client = client is None

    async def submit(
        self,
        *,
        source: DeploymentSource,
        environment: DeploymentEnvironment,
        target_id: str | None,
    ) -> ProviderSubmission:
        try:
            if target_id is None:
                response = await self._client.post(
                    "/sites", json={"name": _site_name(source.project_name, source.project_id)}
                )
                response.raise_for_status()
                site = response.json()
                target_id = site.get("id") if isinstance(site, dict) else None
                if not isinstance(target_id, str):
                    raise DeploymentProviderUnavailableError()
            built = await self._builder.build(
                source.archive,
                runtime_base_url=source.runtime_base_url,
                extra_runtime_headers=source.extra_runtime_headers,
            )
            content = _site_archive(built.files)
            response = await self._client.post(
                f"/sites/{target_id}/deploys",
                params={"draft": "true"} if environment == "preview" else None,
                headers={"Content-Type": "application/zip"},
                content=content,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise DeploymentTimeoutError() from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise DeploymentProviderUnavailableError() from exc
        deployment_id = data.get("id") if isinstance(data, dict) else None
        if not isinstance(deployment_id, str):
            raise DeploymentProviderUnavailableError()
        return ProviderSubmission(
            deployment_id=deployment_id,
            target_id=target_id,
            url=_netlify_url(data, preview=environment == "preview"),
        )

    async def get_status(
        self,
        *,
        deployment_id: str,
        target_id: str | None,
        environment: DeploymentEnvironment,
    ) -> ProviderDeploymentStatus:
        try:
            response = await self._client.get(f"/deploys/{deployment_id}")
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise DeploymentTimeoutError() from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return ProviderDeploymentStatus(
                    status="failed",
                    error_code="provider_project_missing",
                    error_message="The Netlify site or deployment no longer exists.",
                )
            raise DeploymentProviderUnavailableError() from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise DeploymentProviderUnavailableError() from exc
        state = data.get("state") if isinstance(data, dict) else None
        if state in {"ready", "current"}:
            return ProviderDeploymentStatus(
                status="live", url=_netlify_url(data, preview=environment == "preview")
            )
        if state in {"error", "failed"}:
            return ProviderDeploymentStatus(
                status="failed",
                error_code="provider_build_failed",
                error_message="Netlify could not complete this deployment.",
            )
        return ProviderDeploymentStatus(status="building")

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


def _site_name(project_name: str, project_id: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", project_name.lower()).strip("-")[:45] or "project"
    suffix = hashlib.sha1(project_id.encode(), usedforsecurity=False).hexdigest()[:8]
    return f"novy-{slug}-{suffix}"


def _site_archive(files: dict[PurePosixPath, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in sorted(files.items(), key=lambda item: str(item[0])):
            archive.writestr(str(path), content)
        archive.writestr("_redirects", "/* /index.html 200\n")
    return output.getvalue()


def _netlify_url(data: object, *, preview: bool) -> str | None:
    if not isinstance(data, dict):
        return None
    keys = ("deploy_ssl_url", "deploy_url") if preview else ("ssl_url", "url")
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value:
            return value.replace("http://", "https://", 1)
    return None
