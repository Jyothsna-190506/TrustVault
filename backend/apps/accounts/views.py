"""Authentication, session management, and profile endpoints."""

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.utils import get_client_ip, get_user_agent

from .serializers import LoginSerializer, RegisterSerializer, UserProfileSerializer
from .throttles import LoginRateThrottle

User = get_user_model()


class CsrfTokenView(APIView):
    """Issues a CSRF cookie and returns the masked CSRF token for SPA clients."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        token = get_token(request._request)
        return Response({"csrfToken": token}, status=status.HTTP_200_OK)


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    """Registers a new non-privileged TrustVault user account."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            AuditLog.objects.acquire_chain_lock()
            user = serializer.save()
            AuditLog.objects.record(
                action=AuditLog.Action.USER_REGISTERED,
                actor=user,
                metadata={"method": "password_registration"},
                ip_address=get_client_ip(request._request),
                user_agent=get_user_agent(request._request),
            )

        return Response(
            {
                "detail": "Registration successful. Please sign in.",
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """Authenticates a user via server-side sessions and rotates the session key."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]
        django_request = request._request

        user = authenticate(request=django_request, username=email, password=password)
        if user is None:
            matched_user = User.objects.filter(email__iexact=email).first()
            AuditLog.objects.record(
                action=AuditLog.Action.LOGIN_FAILED,
                actor=matched_user,
                metadata={
                    "attempted_email": email,
                    "reason": "invalid_credentials",
                },
                ip_address=get_client_ip(django_request),
                user_agent=get_user_agent(django_request),
            )
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        with transaction.atomic():
            AuditLog.objects.acquire_chain_lock()
            prior_session_key = django_request.session.session_key
            login(django_request, user)
            if prior_session_key and django_request.session.session_key == prior_session_key:
                django_request.session.cycle_key()
            django_request.session.save()

            AuditLog.objects.record(
                action=AuditLog.Action.USER_LOGIN,
                actor=user,
                metadata={"method": "session"},
                ip_address=get_client_ip(django_request),
                user_agent=get_user_agent(django_request),
            )

        return Response(
            {
                "detail": "Login successful.",
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    """Logs out the authenticated user and destroys the server-side session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        django_request = request._request
        actor = request.user

        with transaction.atomic():
            AuditLog.objects.acquire_chain_lock()
            logout(django_request)
            AuditLog.objects.record(
                action=AuditLog.Action.USER_LOGOUT,
                actor=actor,
                metadata={"method": "session"},
                ip_address=get_client_ip(django_request),
                user_agent=get_user_agent(django_request),
            )

        return Response({"detail": "Logged out successfully."}, status=status.HTTP_200_OK)


@method_decorator(csrf_protect, name="dispatch")
class MeView(APIView):
    """Returns or updates safe profile fields for the currently authenticated user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserProfileSerializer(request.user).data, status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)
