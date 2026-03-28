from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests
from requests import Response

from importer.exceptions import JoplinApiError


class JoplinClient:
    def __init__(self, *, base_url: str, token: str, timeout: int = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.session = requests.Session()

    def ensure_notebook(self, title: str) -> str:
        for folder in self._paginate("/folders", params={"fields": "id,title"}):
            if folder["title"] == title:
                return folder["id"]

        payload = {"title": title}
        return self._request("POST", "/folders", json=payload)["id"]

    def get_notebook_id(self, title: str) -> str | None:
        for folder in self._paginate("/folders", params={"fields": "id,title"}):
            if folder["title"] == title:
                return folder["id"]
        return None

    def ensure_tag(self, title: str) -> str:
        for tag in self._paginate("/tags", params={"fields": "id,title"}):
            if tag["title"] == title:
                return tag["id"]

        payload = {"title": title}
        return self._request("POST", "/tags", json=payload)["id"]

    def create_note(self, *, parent_id: str, title: str, body: str) -> str:
        payload = {
            "parent_id": parent_id,
            "title": title,
            "body": body,
        }
        return self._request("POST", "/notes", json=payload)["id"]

    def list_notes(self, *, parent_id: str) -> list[dict[str, Any]]:
        return self._paginate(
            f"/folders/{parent_id}/notes",
            params={"fields": "id,parent_id,title,body,created_time,user_created_time,updated_time,user_updated_time"},
        )

    def update_note(self, *, note_id: str, parent_id: str, title: str, body: str) -> str:
        payload = {
            "parent_id": parent_id,
            "title": title,
            "body": body,
        }
        return self._request("PUT", f"/notes/{note_id}", json=payload)["id"]

    def create_resource(self, path: Path) -> str:
        try:
            with path.open("rb") as handle:
                response = self.session.post(
                    self._url("/resources"),
                    params={"token": self.token},
                    data={
                        "props": json.dumps(
                            {
                                "title": path.name,
                                "filename": path.name,
                                "mime": "application/pdf",
                            }
                        )
                    },
                    files={"data": (path.name, handle, "application/pdf")},
                    timeout=self.timeout,
                )
            response.raise_for_status()
            return response.json()["id"]
        except requests.RequestException as exc:
            raise JoplinApiError(self._sanitize_error(exc)) from exc

    def attach_tag_to_note(self, tag_id: str, note_id: str) -> None:
        self._request("POST", f"/tags/{tag_id}/notes", json={"id": note_id})

    def _paginate(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            page_params = dict(params or {})
            page_params["page"] = page
            data = self._request("GET", path, params=page_params)
            items.extend(data.get("items", []))
            if not data.get("has_more"):
                return items
            page += 1

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request_params = dict(params or {})
        request_params["token"] = self.token
        try:
            response = self.session.request(
                method,
                self._url(path),
                params=request_params,
                json=json,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return self._decode_json_response(response)
        except requests.RequestException as exc:
            raise JoplinApiError(self._sanitize_error(exc)) from exc

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _sanitize_error(self, exc: requests.RequestException) -> str:
        return str(exc).replace(self.token, "[redacted]")

    @staticmethod
    def _decode_json_response(response: Response) -> dict[str, Any]:
        if not response.content or not response.content.strip():
            return {}
        try:
            return response.json()
        except ValueError as exc:
            raise JoplinApiError(f"Invalid JSON response from Joplin API: {response.text[:200]}") from exc
