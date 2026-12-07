import os

import requests

from .base import BaseConnector
from .errors import error_code, failure
from .metadata import retry_seconds, usage_counts

ULTRA = "nvidia/nemotron-3-ultra-550b-a55b"
BASE_URL = "https://integrate.api.nvidia.com/v1"


class NvidiaConnector(BaseConnector):
    provider = "nvidia"

    def __init__(self, model_name: str = ULTRA):
        self.model_name = model_name
        self.api_key = os.getenv("NVIDIA_API_KEY")
        self.request_timeout = 90.0
        self.last_result = {}

    def get_model_name(self):
        return self.model_name

    def validate_connection(self):
        # The public catalogue alone cannot verify permission to run Ultra.
        answer = self.complete("Reply OK.", "Connection test", 0, 64)
        return self.last_result.get("status_code") == 200 and bool(answer.strip())

    def complete(self, system_prompt, user_message, temperature, max_tokens):
        self.last_result = {"status_code": 401}
        if not self.api_key:
            return failure("NVIDIA", self.model_name, 401)
        payload = {
            "model": self.model_name,
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_message}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if self.model_name == ULTRA:
            # Routing and health checks have small output budgets.
            payload["chat_template_kwargs"] = {"enable_thinking": max_tokens >= 2048}
        self.last_result = {"status_code": 502}
        try:
            response = requests.post(
                BASE_URL + "/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload, timeout=self.request_timeout,
            )
            self.last_result.update(status_code=response.status_code,
                                    retry_after=retry_seconds(response.headers))
            if response.status_code != 200:
                return failure("NVIDIA", self.model_name, response.status_code)
            data = response.json()
            if data.get("error"):
                self.last_result["status_code"] = 502
                return failure("NVIDIA", self.model_name, 502, error_code(data))
            choice = data["choices"][0]
            self.last_result.update(usage=usage_counts(data.get("usage")),
                                    finish_reason=choice.get("finish_reason"))
            answer = choice["message"].get("content")
            if isinstance(answer, str) and answer.strip():
                return answer
        except (requests.RequestException, ValueError, IndexError, KeyError, TypeError, AttributeError):
            pass
        self.last_result["status_code"] = 502
        return failure("NVIDIA", self.model_name, 502)
