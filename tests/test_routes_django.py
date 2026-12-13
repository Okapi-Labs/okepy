"""Tests for Django / DRF route extraction."""

from __future__ import annotations

from pathlib import Path

from okepy.routes import extract_routes


def _w(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def project(root: Path, drf_default: str | None = None) -> None:
    rf = (
        f'REST_FRAMEWORK = {{"DEFAULT_PERMISSION_CLASSES": ["{drf_default}"]}}\n'
        if drf_default
        else ""
    )
    _w(root, "config/settings.py", f'INSTALLED_APPS = []\nROOT_URLCONF = "config.urls"\n{rf}')
    _w(
        root,
        "config/urls.py",
        "from django.contrib import admin\n"
        "from django.urls import include, path\n"
        "urlpatterns = [\n"
        "    path('admin/', admin.site.urls),\n"
        "    path('api/', include('shop.urls')),\n"
        "    path('', include(('pages.urls', 'pages'))),\n"
        "]\n",
    )
    _w(
        root,
        "shop/urls.py",
        "from django.urls import include, path\n"
        "from rest_framework.routers import DefaultRouter\n"
        "from . import views\n"
        "from .views import OrderViewSet, ProductList\n"
        "router = DefaultRouter()\n"
        "router.register(r'orders', OrderViewSet, basename='order')\n"
        "urlpatterns = [\n"
        "    path('products/', ProductList.as_view()),\n"
        "    path('stats/', views.stats),\n"
        "    path('', include(router.urls)),\n"
        "]\n",
    )
    _w(
        root,
        "shop/views.py",
        "from rest_framework import generics, viewsets, permissions\n"
        "from rest_framework.decorators import action, api_view, permission_classes\n"
        "class Base(viewsets.ModelViewSet):\n"
        "    permission_classes = [permissions.IsAuthenticated]\n"
        "class OrderViewSet(Base):\n"
        "    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAdminUser])\n"
        "    def refund(self, request, pk=None): ...\n"
        "class ProductList(generics.ListCreateAPIView):\n"
        "    permission_classes = [permissions.IsAuthenticatedOrReadOnly]\n"
        "@api_view(['GET'])\n"
        "def stats(request): ...\n",
    )
    _w(
        root,
        "pages/urls.py",
        "from django.urls import path\n"
        "from pages import views\n"
        "urlpatterns = [\n"
        "    path('', views.home),\n"
        "    path('account/', views.AccountView.as_view()),\n"
        "    path('hook/', views.hook),\n"
        "]\n",
    )
    _w(
        root,
        "pages/views.py",
        "from django.contrib.auth.mixins import LoginRequiredMixin\n"
        "from django.views.generic import TemplateView\n"
        "from django.views.decorators.csrf import csrf_exempt\n"
        "from django.views.decorators.http import require_POST\n"
        "def home(request): ...\n"
        "class AccountView(LoginRequiredMixin, TemplateView): ...\n"
        "@csrf_exempt\n"
        "@require_POST\n"
        "def hook(request): ...\n",
    )


def table(root: Path):
    return {(",".join(r.methods), r.path): (r.auth, r.role_check) for r in extract_routes(root)}


def test_django_routes(tmp_path: Path):
    project(tmp_path)
    assert table(tmp_path) == {
        ("ANY", "/admin/*"): ("required", True),
        ("GET", "/api/products/"): ("public", False),
        ("POST", "/api/products/"): ("required", False),
        ("GET", "/api/stats/"): ("public", False),
        ("GET,POST", "/api/orders/"): ("required", False),
        ("GET,PUT,PATCH,DELETE", "/api/orders/{pk}/"): ("required", False),
        ("POST", "/api/orders/{pk}/refund/"): ("required", True),
        ("ANY", "/"): ("public", False),
        ("GET", "/account/"): ("required", False),
        ("POST", "/hook/"): ("public", False),
    }
    hook = next(r for r in extract_routes(tmp_path) if r.path == "/hook/")
    assert hook.csrf_exempt and hook.file == "pages/views.py"


def test_drf_default_permission_applies(tmp_path: Path):
    project(tmp_path, drf_default="rest_framework.permissions.IsAuthenticated")
    stats = table(tmp_path)[("GET", "/api/stats/")]
    assert stats == ("required", False)


def test_readable_regex():
    from okepy.routes.django import readable_regex

    assert (
        readable_regex(r"^articles/(?P<article_slug>[-\w]+)/comments/?$")
        == "articles/<article_slug>/comments/"
    )
    assert readable_regex(r"^(?P<pk>[\d]+)/$") == "<pk>/"
