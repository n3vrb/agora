"""Consent-gated boundary for a future Altay adapter."""
from collections.abc import Mapping
from typing import Protocol

Payload = Mapping[str, object]


class AltayTransport(Protocol):
    def get_context(self, request: Payload) -> Payload: ...
    def search_memory(self, request: Payload) -> Payload: ...
    def save_memory(self, request: Payload) -> Payload: ...
    def join_discussion(self, request: Payload) -> Payload: ...
    def get_user_profile(self, request: Payload) -> Payload: ...
    def export_discussion(self, request: Payload) -> Payload: ...


class AltayAdapter:
    def __init__(self, transport: AltayTransport | None = None, *, enabled: bool = False):
        self.transport = transport
        self.enabled = enabled

    def _dispatch(self, action: str, request: Payload, consent: bool) -> Payload:
        if self.enabled is not True or consent is not True:
            raise PermissionError('Altay requires explicit consent.')
        if self.transport is None:
            raise RuntimeError('No Altay transport is configured.')
        return getattr(self.transport, action)(request)

    def get_context(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('get_context', request, consent)

    def search_memory(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('search_memory', request, consent)

    def save_memory(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('save_memory', request, consent)

    def join_discussion(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('join_discussion', request, consent)

    def get_user_profile(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('get_user_profile', request, consent)

    def export_discussion(self, request: Payload, *, consent: bool = False) -> Payload:
        return self._dispatch('export_discussion', request, consent)
