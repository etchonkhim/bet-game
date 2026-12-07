from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status


@api_view(["POST"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def register(request):
    username = str(request.data.get("username", "")).strip()
    password = str(request.data.get("password", ""))
    if not username or not password:
        return Response({"detail": "Username and password are required."}, status=400)
    if User.objects.filter(username=username).exists():
        return Response({"detail": "Username already exists."}, status=400)
    user = User.objects.create_user(username=username, password=password)
    login(request, user)
    return Response({"id": user.id, "username": user.username})


@api_view(["POST"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def login_view(request):
    user = authenticate(username=request.data.get("username"), password=request.data.get("password"))
    if user is None:
        return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)
    login(request, user)
    return Response({"id": user.id, "username": user.username})


@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def session_view(request):
    if not request.user.is_authenticated:
        return Response({"authenticated": False})
    return Response(
        {
            "authenticated": True,
            "id": request.user.id,
            "username": request.user.username,
        }
    )


@api_view(["POST"])
def logout_view(request):
    logout(request)
    return Response({"detail": "Logged out."})
