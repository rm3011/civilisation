import asyncio
import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


PROVIDERS = ("openai", "gemini", "anthropic", "deepseek")
DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
    "anthropic": "claude-3-5-haiku-latest",
    "deepseek": "deepseek-chat",
}


@dataclass(frozen=True)
class Decision:
    interpretation: str
    objective: str
    action: str
    reasoning: str
    resources: list[str]
    consequences: list[str]
    confidence: float
    memory_ids: list[int]


class ProviderManager:
    def __init__(self, database="civilization.db", key_file="civilization.key"):
        self.database = database
        self.key_file = Path(key_file)
        self.fernet = Fernet(self._load_or_create_key())
        with self._connect() as connection:
            connection.execute(
                "create table if not exists provider_credentials("
                "provider text primary key,"
                "api_key blob not null,"
                "model text not null,"
                "updated_at text not null"
                ")"
            )
            connection.execute(
                "create table if not exists provider_usage("
                "provider text primary key,"
                "input_tokens integer not null default 0,"
                "output_tokens integer not null default 0,"
                "calls integer not null default 0,"
                "estimated_cost real not null default 0,"
                "average_latency_ms real not null default 0"
                ")"
            )

    def _load_or_create_key(self):
        environment_key = os.environ.get("CIVILIZATION_CREDENTIAL_KEY")
        if environment_key:
            return environment_key.encode()
        if self.key_file.exists():
            return self.key_file.read_bytes().strip()
        key = Fernet.generate_key()
        self.key_file.write_bytes(key)
        try:
            os.chmod(self.key_file, 0o600)
        except OSError:
            pass
        return key

    def _connect(self):
        return sqlite3.connect(self.database)

    def configure(self, provider, api_key, model=None):
        if provider not in PROVIDERS:
            raise ValueError("Unknown provider")
        if not api_key or not api_key.strip():
            raise ValueError("API key is required")
        encrypted = self.fernet.encrypt(api_key.strip().encode())
        selected_model = (model or DEFAULT_MODELS[provider]).strip()
        with self._connect() as connection:
            connection.execute(
                "replace into provider_credentials "
                "(provider,api_key,model,updated_at) values(?,?,?,datetime('now'))",
                (provider, encrypted, selected_model),
            )
            connection.execute(
                "insert or ignore into provider_usage "
                "(provider,input_tokens,output_tokens,calls,estimated_cost,average_latency_ms) "
                "values(?,?,?,?,?,?)",
                (provider, 0, 0, 0, 0.0, 0.0),
            )

    def disconnect(self, provider):
        if provider not in PROVIDERS:
            raise ValueError("Unknown provider")
        with self._connect() as connection:
            connection.execute("delete from provider_credentials where provider=?", (provider,))
            connection.execute(
                "delete from provider_usage where provider=?", (provider,)
            )

    def list_status(self):
        with self._connect() as connection:
            credentials = {
                row[0]: row[1]
                for row in connection.execute(
                    "select provider,model from provider_credentials"
                )
            }
            usage = {
                row[0]: {
                    "input_tokens": row[1],
                    "output_tokens": row[2],
                    "calls": row[3],
                    "estimated_cost": row[4],
                    "average_latency_ms": row[5],
                }
                for row in connection.execute(
                    "select provider,input_tokens,output_tokens,calls,"
                    "estimated_cost,average_latency_ms from provider_usage"
                )
            }
        return [
            {
                "provider": provider,
                "configured": provider in credentials,
                "model": credentials.get(provider),
                "usage": usage.get(
                    provider,
                    {
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "calls": 0,
                        "estimated_cost": 0.0,
                        "average_latency_ms": 0.0,
                    },
                ),
            }
            for provider in PROVIDERS
        ]

    def _credential(self, provider):
        with self._connect() as connection:
            row = connection.execute(
                "select api_key,model from provider_credentials where provider=?",
                (provider,),
            ).fetchone()
        if not row:
            return None, None
        try:
            api_key = self.fernet.decrypt(row[0]).decode()
        except (InvalidToken, UnicodeDecodeError):
            return None, None
        return api_key, row[1]

    def validate_decision(self, value):
        if not isinstance(value, dict):
            raise ValueError("Decision response must be an object")
        required = (
            "interpretation",
            "objective",
            "action",
            "reasoning",
            "resources",
            "consequences",
            "confidence",
            "memory_ids",
        )
        missing = [name for name in required if name not in value]
        if missing:
            raise ValueError(f"Missing decision fields: {', '.join(missing)}")
        confidence = float(value["confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1")
        if not isinstance(value["resources"], list) or not isinstance(value["consequences"], list):
            raise ValueError("Resources and consequences must be lists")
        if not isinstance(value["memory_ids"], list):
            raise ValueError("memory_ids must be a list")
        return Decision(
            interpretation=str(value["interpretation"]),
            objective=str(value["objective"]),
            action=str(value["action"]),
            reasoning=str(value["reasoning"]),
            resources=[str(item) for item in value["resources"]],
            consequences=[str(item) for item in value["consequences"]],
            confidence=confidence,
            memory_ids=[int(item) for item in value["memory_ids"]],
        )

    def _record_usage(self, provider, input_tokens, output_tokens, latency_ms):
        with self._connect() as connection:
            row = connection.execute(
                "select calls,average_latency_ms from provider_usage where provider=?",
                (provider,),
            ).fetchone()
            calls = 1 if row is None else row[0] + 1
            average = (
                float(latency_ms)
                if row is None
                else ((row[1] * row[0]) + float(latency_ms)) / calls
            )
            connection.execute(
                "insert into provider_usage "
                "(provider,input_tokens,output_tokens,calls,estimated_cost,average_latency_ms) "
                "values(?,?,?,?,?,?) "
                "on conflict(provider) do update set "
                "input_tokens=input_tokens+excluded.input_tokens,"
                "output_tokens=output_tokens+excluded.output_tokens,"
                "calls=calls+1,"
                "average_latency_ms=excluded.average_latency_ms",
                (
                    provider,
                    input_tokens,
                    output_tokens,
                    calls,
                    0.0,
                    average,
                ),
            )

    async def decide(self, provider, prompt, timeout=30):
        api_key, model = self._credential(provider)
        if not api_key:
            raise RuntimeError("Provider is not configured")
        return await asyncio.wait_for(
            asyncio.to_thread(self._request, provider, api_key, model, prompt),
            timeout=timeout,
        )

    def _request(self, provider, api_key, model, prompt):
        import time

        started = time.monotonic()
        system = (
            "Return only a valid JSON object for an action decision. "
            "Do not execute code or omit required fields."
        )
        if provider == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            body = {
                "model": model,
                "max_tokens": 500,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            }
        elif provider == "gemini":
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
            )
            headers = {"content-type": "application/json"}
            body = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }
        else:
            url = (
                "https://api.deepseek.com/chat/completions"
                if provider == "deepseek"
                else "https://api.openai.com/v1/chat/completions"
            )
            headers = {
                "authorization": f"Bearer {api_key}",
                "content-type": "application/json",
            }
            body = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            }

        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode())
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"Provider returned HTTP {error.code}") from None
        except urllib.error.URLError as error:
            raise RuntimeError("Provider is unreachable") from error

        if provider == "anthropic":
            text = "".join(
                block.get("text", "")
                for block in payload.get("content", [])
                if block.get("type") == "text"
            )
            usage = payload.get("usage", {})
            input_tokens = int(usage.get("input_tokens", 0))
            output_tokens = int(usage.get("output_tokens", 0))
        elif provider == "gemini":
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            usage = payload.get("usageMetadata", {})
            input_tokens = int(usage.get("promptTokenCount", 0))
            output_tokens = int(usage.get("candidatesTokenCount", 0))
        else:
            text = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage", {})
            input_tokens = int(usage.get("prompt_tokens", 0))
            output_tokens = int(usage.get("completion_tokens", 0))

        latency_ms = (time.monotonic() - started) * 1000
        self._record_usage(
            provider,
            input_tokens,
            output_tokens,
            latency_ms,
        )
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            raise RuntimeError("Provider response was not valid JSON") from None
        return self.validate_decision(value)
