import time
from google import genai
from google.genai import errors, types
import config
import state


class GeminiError(Exception):
    pass


class GeminiClient:
    def __init__(self, keys=None, model=None, max_retries=4):
        self.keys = list(keys or config.GEMINI_KEYS)
        if model:
            self.models = [model]
            for m in config.model_chain():
                if m not in self.models:
                    self.models.append(m)
        else:
            self.models = config.model_chain()
        self.max_retries = max_retries
        self._min_interval = 60.0 / max(int(getattr(config, "GEMINI_RPM", 18) or 18), 1)
        self._last_call = 0.0
        if not self.keys:
            raise GeminiError("no GEMINI keys configured")

    def _throttle(self) -> None:
        wait = self._min_interval - (time.time() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.time()

    @staticmethod
    def _config(model: str, *, temperature: float | None = None,
                thinking_level: str | None = None,
                max_output_tokens: int | None = None,
                response_schema=None,
                http_timeout_ms: int | None = None):
        kwargs = {}
        if temperature is not None:
            # Gemini 4 ignores in-range sampling params; keeping them is harmless
            # for older models and avoids a branch in every call site.
            kwargs["temperature"] = temperature
        if max_output_tokens:
            kwargs["max_output_tokens"] = max_output_tokens
        if response_schema is not None:
            kwargs["response_mime_type"] = "application/json"
            kwargs["response_schema"] = response_schema
        if thinking_level and model.startswith("gemini-4"):
            kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=thinking_level
            )
        if http_timeout_ms:
            kwargs["http_options"] = types.HttpOptions(timeout=int(http_timeout_ms))
        return types.GenerateContentConfig(**kwargs)

    @staticmethod
    def _model_dead(msg: str) -> bool:
        m = msg.lower()
        return any(
            s in m
            for s in (
                "not found",
                "not supported",
                "unsupported",
                "does not exist",
                "invalid model",
                "model is not",
            )
        )

    def _call(self, model: str, key: str, prompt: str, cfg):
        self._throttle()
        state.bump_gemini()
        client = genai.Client(api_key=key)
        return client.models.generate_content(model=model, contents=prompt, config=cfg)

    def generate(
        self, prompt: str, temperature: float = 0.7, thinking_level: str | None = None
    ) -> str:
        failures = []
        for model in self.models:
            if config.kill_requested():
                raise GeminiError("kill switch on")
            attempts = 0
            idx = 0
            while attempts < self.max_retries:
                key = self.keys[idx % len(self.keys)]
                try:
                    resp = self._call(
                        model,
                        key,
                        prompt,
                        self._config(
                            model,
                            temperature=temperature,
                            thinking_level=thinking_level,
                        ),
                    )
                    text = (resp.text or "").strip()
                    if not text:
                        raise GeminiError("empty response")
                    return text
                except errors.APIError as e:
                    code = getattr(e, "code", None)
                    if self._model_dead(str(e)):
                        failures.append(f"{model}: dead ({e})")
                        break
                    if code in (429, 503, 500, None):
                        failures.append(f"{model}: {code}")
                        idx += 1
                        attempts += 1
                        time.sleep(min(2**attempts, 30))
                        continue
                    raise GeminiError(str(e)) from e
                except Exception as e:
                    failures.append(f"{model}: {e}")
                    idx += 1
                    attempts += 1
                    time.sleep(min(2**attempts, 30))
        raise GeminiError(f"all models failed: {' | '.join(failures[-8:])}")

    def generate_structured(
        self,
        prompt: str,
        schema,
        thinking_level: str = "high",
        max_output_tokens: int = 8192,
        http_timeout_ms: int | None = None,
    ):
        """JSON output constrained by a Pydantic schema (Gemini 4 structured output)."""
        failures = []
        for model in self.models:
            if config.kill_requested():
                raise GeminiError("kill switch on")
            attempts = 0
            idx = 0
            while attempts < self.max_retries:
                key = self.keys[idx % len(self.keys)]
                try:
                    resp = self._call(
                        model,
                        key,
                        prompt,
                        self._config(
                            model,
                            thinking_level=thinking_level,
                            max_output_tokens=max_output_tokens,
                            response_schema=schema,
                            http_timeout_ms=http_timeout_ms,
                        ),
                    )
                    parsed = getattr(resp, "parsed", None)
                    if isinstance(parsed, dict):
                        return schema.model_validate(parsed)
                    if parsed is not None:
                        return parsed
                    text = (resp.text or "").strip()
                    if not text:
                        raise GeminiError("empty structured response")
                    return schema.model_validate_json(text)
                except errors.APIError as e:
                    code = getattr(e, "code", None)
                    if self._model_dead(str(e)):
                        failures.append(f"{model}: dead ({e})")
                        break
                    if code in (429, 503, 500, None):
                        failures.append(f"{model}: {code}")
                        idx += 1
                        attempts += 1
                        time.sleep(min(2**attempts, 30))
                        continue
                    raise GeminiError(str(e)) from e
                except Exception as e:
                    failures.append(f"{model}: {e}")
                    idx += 1
                    attempts += 1
                    time.sleep(min(2**attempts, 30))
        raise GeminiError(f"all models failed: {' | '.join(failures[-8:])}")

    def generate_json(self, prompt: str, temperature: float = 0.5):
        import json
        import re

        text = self.generate(
            prompt + "\n\nReturn ONLY valid JSON. No markdown fences, no commentary.",
            temperature=temperature,
        )
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.M)
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
        end = max(text.rfind("}"), text.rfind("]"))
        if end > start:
            text = text[start : end + 1]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        salvaged = _salvage_truncated(text)
        if salvaged is not None:
            return salvaged
        raise GeminiError(f"invalid json: {text[:300]}")


def _salvage_truncated(text: str):
    import json

    closers = []
    depth = 0
    in_str = False
    esc = False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 2 and ch == "}":
                closers.append(i)
    for pos in reversed(closers[-6:]):
        candidate = text[: pos + 1] + "]}"
        try:
            data = json.loads(candidate)
            if isinstance(data, dict) and data.get("scenes"):
                return data
        except json.JSONDecodeError:
            continue
    return None
