import csv
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic
from google import genai
from openai import OpenAI

from log_to_sheets import fetch_done_today, append_single_result

BRANDS = {
    "Warmy":       ["warmy", "warmy.io"],
    "Mailreach":   ["mailreach"],
    "Instantly":   ["instantly", "instantly.ai"],
    "Folderly":    ["folderly"],
    "Validity":    ["validity"],
    "Mailwarm":    ["mailwarm"],
    "InboxAlly":   ["inboxally"],
    "WarmUpInbox": ["warmupinbox"],
    "LemWarm":     ["lemwarm"],
    "Trulyinbox":  ["trulyinbox"],
    "SmartLead":   ["smartlead", "smartlead.ai"],
    "Warmbox":     ["warmbox"],
}


def detect_brands(text):
    """Returns (mentioned_list_ordered_by_position, warmy_rank_or_None)."""
    text_lower = text.lower()
    first_pos = {}
    for brand, aliases in BRANDS.items():
        for alias in aliases:
            idx = text_lower.find(alias)
            if idx != -1 and (brand not in first_pos or idx < first_pos[brand]):
                first_pos[brand] = idx
    ordered = sorted(first_pos, key=first_pos.__getitem__)
    warmy_pos = (ordered.index("Warmy") + 1) if "Warmy" in ordered else None
    return ordered, warmy_pos


def _load_prompts():
    with open(Path(__file__).parent / "prompts.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _query_openai(prompt_text):
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    resp = client.responses.create(
        model="gpt-5",
        tools=[{"type": "web_search_preview"}],
        input=prompt_text,
    )
    return resp.output_text


def _query_anthropic(prompt_text):
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8096,
        tools=[{"type": "web_search_20250305", "name": "web_search"}],
        messages=[{"role": "user", "content": prompt_text}],
    )
    return "\n".join(b.text for b in resp.content if hasattr(b, "text"))


def _query_gemini(prompt_text):
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt_text,
        config={"tools": [{"google_search": {}}]},
    )
    return resp.text


def _query_perplexity(prompt_text):
    client = OpenAI(
        api_key=os.environ["PERPLEXITY_API_KEY"],
        base_url="https://api.perplexity.ai",
    )
    resp = client.chat.completions.create(
        model="sonar",
        messages=[{"role": "user", "content": prompt_text}],
    )
    return resp.choices[0].message.content


_QUERIERS = {
    "ChatGPT":    _query_openai,
    "Claude":     _query_anthropic,
    "Gemini":     _query_gemini,
    "Perplexity": _query_perplexity,
}

_WORKERS = {
    "Gemini": 1,  # sequential — avoids 503 overload errors
}


def _with_retry(fn, *args, retries=5, base_delay=10):
    for attempt in range(retries):
        try:
            return fn(*args)
        except Exception as e:
            if attempt == retries - 1:
                raise
            delay = base_delay * (2 ** attempt)
            print(f"  [retry {attempt + 1}/{retries}] {e} — waiting {delay}s")
            time.sleep(delay)


def _run_and_save(prompt, llm_name, querier):
    response = _with_retry(querier, prompt["prompt"])
    brands_mentioned, warmy_position = detect_brands(response)
    result = {
        "prompt_id":        prompt["id"],
        "prompt":           prompt["prompt"],
        "country":          prompt["country"],
        "topic":            prompt["topic"],
        "llm":              llm_name,
        "response_text":    response,
        "brands_mentioned": ",".join(brands_mentioned),
        "warmy_mentioned":  "Warmy" in brands_mentioned,
        "warmy_position":   warmy_position,
    }
    append_single_result(result)
    return result


def _run_llm(llm_name, querier, prompts, done_today):
    tasks = [p for p in prompts if (p["id"], llm_name) not in done_today]
    count = 0
    with ThreadPoolExecutor(max_workers=_WORKERS.get(llm_name, 10)) as executor:
        futures = {executor.submit(_run_and_save, p, llm_name, querier): p for p in tasks}
        for future in as_completed(futures):
            future.result()
            count += 1
    return count


def run_all_queries():
    prompts = _load_prompts()
    done_today = fetch_done_today()

    total = 0
    with ThreadPoolExecutor(max_workers=len(_QUERIERS)) as executor:
        futures = {
            executor.submit(_run_llm, name, querier, prompts, done_today): name
            for name, querier in _QUERIERS.items()
        }
        for future in as_completed(futures):
            total += future.result()
    return total
