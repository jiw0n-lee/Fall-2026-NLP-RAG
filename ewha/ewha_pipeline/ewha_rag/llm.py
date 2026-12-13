"""Solar Mini 4 client with a hard per-question call budget."""
import os, time, json, random, threading
from openai import OpenAI
from .answers import API_ERROR_PREFIX

MODEL = "solar-mini4-260922"
MAX_TOKENS = 4096          # assignment upper bound
MAX_CALLS_PER_Q = 5        # assignment agentic limit
EMB_PASSAGE = "solar-embedding-2-passage"
EMB_QUERY = "solar-embedding-2-query"

RETRIES = 8                # rate limits (429) are common when running in parallel
_call_log_lock = threading.Lock()

def _backoff(attempt, err):
    """Exponential backoff with jitter; waits longer on rate-limit errors."""
    base = 5 if "429" in str(err) else 1
    time.sleep(min(60, base * 2 ** attempt) * (0.75 + 0.5 * random.random()))

_client = None
def client():
    global _client
    if _client is None:
        key = os.environ.get("UPSTAGE_API_KEY")
        if not key and os.path.exists(".env"):          # optional local .env (never submitted)
            for ln in open(".env", encoding="utf-8-sig"):
                if ln.strip().startswith("UPSTAGE_API_KEY="):
                    key = ln.split("=", 1)[1].strip().strip('"\'')
        if not key:
            raise RuntimeError("Set UPSTAGE_API_KEY environment variable.")
        _client = OpenAI(api_key=key, base_url="https://api.upstage.ai/v1")
    return _client


class CallBudget:
    """Counts LLM calls for one question and refuses the 6th."""
    def __init__(self, qid, log_fh=None, *, request_attempts=RETRIES):
        self.qid, self.n, self.log_fh = qid, 0, log_fh
        self.api_errors = []
        self.request_attempts = request_attempts

    def chat(self, messages, temperature=0.0, max_tokens=1024, role="", **kw):
        if self.n >= MAX_CALLS_PER_Q:
            raise RuntimeError(f"{self.qid}: LLM call budget ({MAX_CALLS_PER_Q}) exceeded")
        assert max_tokens <= MAX_TOKENS
        self.n += 1
        api_error = None
        for attempt in range(self.request_attempts):
            try:
                api = client()
                if self.request_attempts == 1:
                    api = api.with_options(max_retries=0)
                r = api.chat.completions.create(
                    model=MODEL, messages=messages, temperature=temperature,
                    max_tokens=max_tokens, **kw)
                out = r.choices[0].message.content or ""
                break
            except Exception as e:
                if attempt == self.request_attempts - 1:
                    api_error = {"call": self.n, "role": role, "type": type(e).__name__,
                                 "status_code": getattr(e, "status_code", None),
                                 "attempts": attempt + 1}
                    self.api_errors.append(api_error)
                    out = f"{API_ERROR_PREFIX} {e}"
                else:
                    _backoff(attempt, e)
        if self.log_fh:
            entry = {"qid": self.qid, "call": self.n, "role": role, "model": MODEL,
                     "max_tokens": max_tokens, "temperature": temperature, "attempts": attempt + 1,
                     "api_error": api_error, "output": out}
            with _call_log_lock:
                self.log_fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                self.log_fh.flush()
        return out


def embed(texts, query=False, batch=64):
    model = EMB_QUERY if query else EMB_PASSAGE
    vecs = []
    for i in range(0, len(texts), batch):
        for attempt in range(RETRIES):
            try:
                r = client().embeddings.create(model=model, input=texts[i:i + batch],
                                               encoding_format="float")
                break
            except Exception as e:
                if attempt == RETRIES - 1: raise
                _backoff(attempt, e)
        vecs += [d.embedding for d in sorted(r.data, key=lambda d: d.index)]
    return vecs
