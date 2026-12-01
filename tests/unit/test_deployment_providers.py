from __future__ import annotations

import io
import json
import zipfile
from hashlib import sha1
from pathlib import PurePosixPath

import httpx
import pytest
from app.application.ports.deployment_provider import DeploymentSource
from app.application.ports.static_site_builder import BuiltStaticSite
from app.domain.errors import DeploymentProviderUnavailableError
from app.infrastructure.deployment.netlify import NetlifyDeploymentProvider
from app.infrastructure.deployment.vercel import VercelDeploymentProvider

_ENVIRONMENT_CONTENT = (
    b"VITE_NOVY_RUNTIME_BASE_URL=https://api.novy.test\n"
    b'VITE_NOVY_RUNTIME_EXTRA_HEADERS={"ngrok-browser-warning":"bypass"}\n'
)
_ENVIRONMENT_DIGEST = sha1(_ENVIRONMENT_CONTENT, usedforsecurity=False).hexdigest()


def _source() -> DeploymentSource:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("generated-app/package.json", "{}")
        archive.writestr("generated-app/index.html", "<main>Novy</main>")
    return DeploymentSource(
        project_id="project_1",
        project_name="My App",
        archive=output.getvalue(),
        runtime_base_url="https://api.novy.test",
        extra_runtime_headers='{"ngrok-browser-warning":"bypass"}',
    )


class FakeBuilder:
    async def build(
        self,
        archive: bytes,
        *,
        runtime_base_url: str,
        extra_runtime_headers: str = "",
    ) -> BuiltStaticSite:
        assert archive
        assert runtime_base_url == "https://api.novy.test"
        assert extra_runtime_headers == '{"ngrok-browser-warning":"bypass"}'
        return BuiltStaticSite(files={PurePosixPath("index.html"): b"<main>Novy</main>"})


@pytest.mark.unit
async def test_vercel_uploads_source_and_maps_ready_status() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/v2/files":
            assert request.headers["authorization"] == "Bearer token"
            assert request.headers["x-vercel-digest"]
            if request.headers["x-vercel-digest"] == _ENVIRONMENT_DIGEST:
                assert request.content == (
                    b"VITE_NOVY_RUNTIME_BASE_URL=https://api.novy.test\n"
                    b'VITE_NOVY_RUNTIME_EXTRA_HEADERS={"ngrok-browser-warning":"bypass"}\n'
                )
            return httpx.Response(200, json={})
        if request.method == "PATCH":
            assert request.url.path == "/v9/projects/prj_1"
            assert json.loads(request.content) == {"ssoProtection": None}
            return httpx.Response(200, json={"id": "prj_1"})
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["projectSettings"]["framework"] == "vite"
            assert body["target"] == "production"
            environment_file = next(
                file for file in body["files"] if file["file"] == ".env.production"
            )
            assert environment_file["sha"]
            return httpx.Response(
                200,
                json={"id": "dpl_1", "projectId": "prj_1", "url": "build.vercel.app"},
            )
        return httpx.Response(
            200,
            json={
                "readyState": "READY",
                "url": "build.vercel.app",
                "alias": ["my-app.vercel.app"],
            },
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.vercel.com"
    )
    provider = VercelDeploymentProvider(
        token="token", team_id="team_1", timeout_seconds=5, client=client
    )

    submission = await provider.submit(source=_source(), environment="production", target_id=None)
    status = await provider.get_status(
        deployment_id=submission.deployment_id,
        target_id=submission.target_id,
        environment="production",
    )

    assert submission.target_id == "prj_1"
    assert status.status == "live"
    assert status.url == "https://my-app.vercel.app"
    assert len(requests) == 7
    assert any(request.method == "PATCH" for request in requests)
    await client.aclose()


@pytest.mark.unit
async def test_vercel_recreates_a_deleted_target_project() -> None:
    deployment_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/files":
            return httpx.Response(200, json={})
        if request.url.path == "/v13/deployments":
            body = json.loads(request.content)
            deployment_requests.append(body)
            if "project" in body:
                return httpx.Response(
                    404,
                    json={"error": {"code": "not_found", "message": "Project not found."}},
                )
            return httpx.Response(
                200,
                json={
                    "id": "dpl_replacement",
                    "projectId": "prj_replacement",
                    "url": "new.vercel.app",
                },
            )
        if request.method == "PATCH":
            assert request.url.path == "/v9/projects/prj_replacement"
            return httpx.Response(200, json={"id": "prj_replacement"})
        return httpx.Response(500, json={})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.vercel.com"
    )
    provider = VercelDeploymentProvider(
        token="token", team_id="team_1", timeout_seconds=5, client=client
    )
    try:
        submission = await provider.submit(
            source=_source(), environment="preview", target_id="prj_missing"
        )
    finally:
        await client.aclose()

    assert submission.deployment_id == "dpl_replacement"
    assert submission.target_id == "prj_replacement"
    assert len(deployment_requests) == 2
    assert deployment_requests[0]["project"] == "prj_missing"
    assert "project" not in deployment_requests[1]


@pytest.mark.unit
async def test_vercel_preserves_provider_error_details() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/files":
            return httpx.Response(200, json={})
        if request.url.path == "/v13/deployments":
            return httpx.Response(
                403,
                json={"error": {"code": "forbidden", "message": "Insufficient permissions."}},
            )
        return httpx.Response(500, json={})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.vercel.com"
    )
    provider = VercelDeploymentProvider(
        token="token", team_id="team_1", timeout_seconds=5, client=client
    )
    try:
        with pytest.raises(DeploymentProviderUnavailableError) as caught:
            await provider.submit(source=_source(), environment="preview", target_id=None)
    finally:
        await client.aclose()

    assert "forbidden" in caught.value.message
    assert caught.value.details["statusCode"] == 403
    assert caught.value.details["code"] == "forbidden"


@pytest.mark.unit
async def test_vercel_missing_deployment_is_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v13/deployments/dpl_gone"
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "Not found"}})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.vercel.com"
    )
    provider = VercelDeploymentProvider(
        token="token", team_id="team_1", timeout_seconds=5, client=client
    )
    try:
        status = await provider.get_status(
            deployment_id="dpl_gone", target_id="prj_1", environment="preview"
        )
    finally:
        await client.aclose()

    assert status.status == "failed"
    assert status.error_code == "provider_project_missing"


@pytest.mark.unit
async def test_netlify_missing_deployment_is_reported_as_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/deploys/dep_gone"
        return httpx.Response(404, json={"message": "Not found"})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.netlify.com/api/v1"
    )
    provider = NetlifyDeploymentProvider(
        token="token", timeout_seconds=5, builder=FakeBuilder(), client=client
    )
    try:
        status = await provider.get_status(
            deployment_id="dep_gone", target_id="site_1", environment="preview"
        )
    finally:
        await client.aclose()

    assert status.status == "failed"
    assert status.error_code == "provider_project_missing"


@pytest.mark.unit
async def test_netlify_creates_site_and_uploads_spa_archive() -> None:
    uploaded = b""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal uploaded
        if request.url.path == "/api/v1/sites":
            return httpx.Response(200, json={"id": "site_1"})
        if request.method == "POST":
            uploaded = request.content
            assert request.url.params["draft"] == "true"
            return httpx.Response(
                200,
                json={"id": "deploy_1", "deploy_ssl_url": "https://preview.netlify.app"},
            )
        return httpx.Response(
            200,
            json={
                "id": "deploy_1",
                "state": "ready",
                "deploy_ssl_url": "https://preview.netlify.app",
            },
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="https://api.netlify.com/api/v1"
    )
    provider = NetlifyDeploymentProvider(
        token="token", timeout_seconds=5, builder=FakeBuilder(), client=client
    )

    submission = await provider.submit(source=_source(), environment="preview", target_id=None)
    status = await provider.get_status(
        deployment_id=submission.deployment_id,
        target_id=submission.target_id,
        environment="preview",
    )

    with zipfile.ZipFile(io.BytesIO(uploaded)) as archive:
        assert archive.read("_redirects") == b"/* /index.html 200\n"
        assert archive.read("index.html") == b"<main>Novy</main>"
    assert status.status == "live"
    assert submission.target_id == "site_1"
    await client.aclose()
