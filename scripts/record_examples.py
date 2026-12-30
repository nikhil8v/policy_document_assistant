"""Ask Gemini the example questions and save its replies for `make demo`."""

import sys
import time

import yaml

from policy_assistant import store
from policy_assistant.answer import answer_question
from policy_assistant.embed import Embedder
from policy_assistant.model import GeminiModel, RecordingModel
from policy_assistant.settings import PROJECT_ROOT, Settings

EXAMPLES_FILE = PROJECT_ROOT / "data" / "example_questions.yaml"


def main() -> int:
    settings = Settings()
    sys.stdout.reconfigure(encoding="utf-8")
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        print("Recording needs GEMINI_API_KEY in .env", file=sys.stderr)
        return 1
    live = GeminiModel(key, settings.gemini_model, settings.gemini_requests_per_minute)
    model = RecordingModel(live, settings.recordings_dir)
    embedder = Embedder(settings.embedding_model, settings.model_cache_dir)
    started = time.time()

    with store.connect(settings.database_url) as connection:
        for question in yaml.safe_load(EXAMPLES_FILE.read_text(encoding="utf-8")):
            result = answer_question(connection, embedder, model, question)
            print(f"{result.status} ({result.reason or 'ok'}): {question}\n  {result.answer}")
            if result.status == "unavailable":
                print("Stopped. Older recordings were kept.", file=sys.stderr)
                return 1

    # Every question now has a fresh reply, so older ones can never be used again.
    for path in settings.recordings_dir.glob("*.json"):
        if path.stat().st_mtime < started:
            path.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
