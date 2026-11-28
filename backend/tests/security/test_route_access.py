"""Toda ruta de la API declara su nivel de acceso (ARCHITECTURE §8.2)."""

from app.core.enums import Role
from app.core.permissions import ROLE_PERMISSIONS, Permission
from tests.security.harness import api_routes

PUBLIC_ROUTES = {
    "POST /api/v1/auth/login",
    # Crear cuenta: rate limit por IP, campo trampa y la productora queda esperando aprobación.
    "POST /api/v1/auth/signup",
    "POST /api/v1/auth/refresh",
    "POST /api/v1/auth/logout",
    "POST /api/v1/auth/password-reset",
    "POST /api/v1/auth/password-reset/confirm",
    "GET /api/v1/auth/invitations/{token}",
    "POST /api/v1/auth/invitations/accept",
    # Entrar con huella/cara: desafío de un solo uso + firma verificada contra la clave pública.
    "POST /api/v1/auth/passkeys/login/options",
    "POST /api/v1/auth/passkeys/login",
    # Propuesta pública: solo con el token, lista blanca del snapshot (ARCHITECTURE §8.4).
    "GET /api/v1/public/proposals/{token}",
    # Aceptar / rechazar: solo con el token, hash del contenido visto y rate limit por IP.
    "POST /api/v1/public/proposals/{token}/accept",
    "POST /api/v1/public/proposals/{token}/reject",
    # PDF del mismo snapshot público (P-03).
    "GET /api/v1/public/proposals/{token}/pdf",
    # Aprobación de diseños por link: solo con el token, lista blanca y rate limit por IP.
    "GET /api/v1/public/approvals/{token}",
    "GET /api/v1/public/approvals/{token}/file",
    "POST /api/v1/public/approvals/{token}/decision",
    # Resumen de la mañana (lo llama GitHub Actions): no devuelve nada, rate limit y cada persona
    # recibe a lo sumo uno por día (reminder_log), así que llamarlo de más no molesta a nadie.
    "POST /api/v1/reminders/run",
}

# Panel de la dueña de la plataforma: 404 para cualquier otra persona (tests/platform_admin).
PLATFORM_ROUTES = {
    "GET /api/v1/admin/overview",
    "POST /api/v1/admin/users/{user_id}/suspend",
    "POST /api/v1/admin/users/{user_id}/reactivate",
    "POST /api/v1/admin/organizations/{organization_id}/suspend",
    "POST /api/v1/admin/organizations/{organization_id}/reactivate",
    "POST /api/v1/admin/sessions/{session_id}/close",
    "POST /api/v1/admin/organizations/{organization_id}/approve",
}


def test_every_route_declares_exactly_one_access_level() -> None:
    routes = api_routes()
    assert routes
    for route in routes:
        assert route.access in {"public", "authenticated", "permission", "platform"}, (
            f"{route.id} declara acceso '{route.access}': usá Public, CurrentAuth, require() o"
            " PlatformAdmin"
        )


def test_public_routes_are_exactly_the_reviewed_list() -> None:
    public = {r.id for r in api_routes() if r.access == "public"}
    assert public == PUBLIC_ROUTES, (
        "Una ruta pública nueva tiene que revisarse y agregarse a PUBLIC_ROUTES"
    )


def test_platform_routes_are_exactly_the_reviewed_list() -> None:
    platform = {r.id for r in api_routes() if r.access == "platform"}
    assert platform == PLATFORM_ROUTES, (
        "Una ruta nueva del panel de la plataforma tiene que revisarse y agregarse acá"
    )


def test_every_permission_is_granted_to_owner() -> None:
    assert set(Permission) == set(ROLE_PERMISSIONS[Role.OWNER])
