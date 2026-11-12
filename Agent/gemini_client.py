"""
Google Gemini API Client for xv6 AI Agent
Course: CSL3030 Operating Systems Lab, IIT Jodhpur

Provides direct HTTP communication with Google Gemini API:
- Zero heavy dependencies (uses standard requests / urllib).
- Uses JSON mode (responseMimeType: "application/json") for reliable structured tool calling.
- Supports configurable models (defaults to gemini-2.5-flash).
"""

import json
import os
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional


class GeminiClient:
    """Client for Google Gemini REST API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gemini-flash-lite-latest",
        temperature: float = 0.2
    ):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "").strip()
        self.model = os.environ.get("GEMINI_MODEL", "").strip() or model
        self.temperature = temperature

    def is_configured(self) -> bool:
        """Returns True if an API key is available."""
        return bool(self.api_key)

    def _call_api(self, model_name: str, system_prompt: str, contents: List[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.api_key}"

        payload = {
            "systemInstruction": {
                "parts": [{"text": system_prompt}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json"
            }
        }

        req_data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=req_data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=30) as resp:
            resp_bytes = resp.read()
            return json.loads(resp_bytes.decode("utf-8"))

    def generate(self, system_prompt: str, contents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Sends contents to Gemini API with structured JSON output enforcement.
        Includes automatic fallback to gemini-flash-lite-latest if a 503/429/404 occurs.
        """
        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY is not set! Please set the GEMINI_API_KEY environment variable "
                "or pass it when initializing GeminiClient."
            )

        data = None
        models_to_try = [self.model]
        if "gemini-flash-lite-latest" not in models_to_try:
            models_to_try.append("gemini-flash-lite-latest")

        last_error = None
        for m in models_to_try:
            try:
                data = self._call_api(m, system_prompt, contents)
                break
            except urllib.error.HTTPError as e:
                last_error = e
                # If 503 (high demand) or 404 (not found) or 429 (rate limit), try next model
                if e.code in (503, 404, 429) and m != models_to_try[-1]:
                    continue
                error_body = e.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Gemini API HTTP {e.code} Error on {m}: {error_body}")
            except urllib.error.URLError as e:
                raise RuntimeError(f"Network error contacting Gemini API: {e.reason}")

        if data is None and last_error is not None:
            raise RuntimeError(f"Gemini API Error: {last_error}")

        try:
            candidate = data["candidates"][0]
            raw_text = candidate["content"]["parts"][0]["text"].strip()
            return json.loads(raw_text)
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            raise RuntimeError(f"Failed to parse Gemini JSON response: {e}\nRaw response: {data}")

