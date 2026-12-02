from __future__ import annotations
import json
from typing import Protocol
import requests
from . import config

class LLMClient(Protocol):
    def generate(self, messages: list[dict], max_tokens: int | None = None, json_object: bool = False) -> str: ...

class LocalTransformersLLMClient:
    def __init__(self, model_path=None):
        self.model_path = model_path or config.QWEN_PATH
        self._tokenizer = None
        self._model = None
    def _load(self):
        if self._tokenizer is not None and self._model is not None:
            return self._tokenizer, self._model
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(str(self.model_path), trust_remote_code=True, local_files_only=True, use_fast=False)
        self._model = AutoModelForCausalLM.from_pretrained(str(self.model_path), trust_remote_code=True, local_files_only=True, device_map="auto", torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32)
        self._model.eval()
        return self._tokenizer, self._model
    @staticmethod
    def _apply_chat_template(tokenizer, messages):
        kwargs = dict(tokenize=False, add_generation_prompt=True)
        try:
            return tokenizer.apply_chat_template(messages, enable_thinking=False, **kwargs)
        except TypeError:
            return tokenizer.apply_chat_template(messages, **kwargs)
    def generate(self, messages: list[dict], max_tokens: int | None = None, json_object: bool = False) -> str:
        import torch
        tok, model = self._load()
        prompt = self._apply_chat_template(tok, messages)
        inputs = tok(prompt, return_tensors="pt")
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=max_tokens or config.LLM_MAX_NEW_TOKENS, do_sample=False, pad_token_id=tok.eos_token_id, eos_token_id=tok.eos_token_id, min_new_tokens=1)
        gen_ids = out[0][inputs["input_ids"].shape[1]:]
        return tok.decode(gen_ids, skip_special_tokens=True).strip()

class YandexLLMClient:
    def __init__(self):
        self.url = config.YANDEX_COMPLETION_URL
        self.model_uri = config.yandex_model_uri()
        if not self.model_uri:
            raise RuntimeError("Не задан YANDEX_MODEL_URI или YANDEX_FOLDER_ID")
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if config.YANDEX_API_KEY:
            headers["Authorization"] = f"Api-Key {config.YANDEX_API_KEY}"
        elif config.YANDEX_IAM_TOKEN:
            headers["Authorization"] = f"Bearer {config.YANDEX_IAM_TOKEN}"
        else:
            raise RuntimeError("Не задан YANDEX_API_KEY или YANDEX_IAM_TOKEN")
        return headers
    def generate(self, messages: list[dict], max_tokens: int | None = None, json_object: bool = False) -> str:
        payload = {
            "modelUri": self.model_uri,
            "completionOptions": {"stream": False, "temperature": config.LLM_TEMPERATURE, "maxTokens": str(max_tokens or config.LLM_MAX_NEW_TOKENS), "reasoningOptions": {"mode": "DISABLED"}},
            "messages": [{"role": m["role"], "text": m["content"]} for m in messages],
        }
        if json_object:
            payload["jsonObject"] = True
        resp = requests.post(self.url, headers=self._headers(), data=json.dumps(payload), timeout=120)
        resp.raise_for_status()
        data = resp.json()
        # В разных версиях документации/SDK ответ встречается как с оберткой result,
        # так и с alternatives на верхнем уровне. Поддерживаем оба формата.
        result = data.get("result", data)
        alternatives = result.get("alternatives", [])
        if not alternatives:
            raise RuntimeError(f"Yandex API вернул ответ без alternatives: {data}")
        return alternatives[0].get("message", {}).get("text", "").strip()

def get_llm_client(provider: str | None = None) -> LLMClient:
    provider = (provider or config.LLM_PROVIDER or "local").strip().lower()
    if provider == "local":
        return LocalTransformersLLMClient()
    if provider == "yandex":
        return YandexLLMClient()
    raise ValueError("LLM_PROVIDER должен быть 'local' или 'yandex'")
