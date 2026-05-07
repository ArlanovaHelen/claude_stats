import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")
sys.path.insert(0, str(Path(__file__).parent.parent))

from render_dashboard import render_to_png
from post_to_slack import post_image

OUTPUT_PNG = str(Path(__file__).parent / "dashboard.png")

_PROMPT = """You are a GEO (Generative Engine Optimization) analyst for the email warmup tools market.

Today is {today}. Generate a realistic daily GEO statistics report for Warmy (warmy.io) — a premium email warmup tool.

Tracked competitors: Mailreach, Instantly, Folderly, Validity, Mailwarm, InboxAlly, WarmUpInbox, LemWarm, Trulyinbox, SmartLead, Warmbox

Context:
- Warmy is a premium tool known for deep analytics and a large warmup network (~40K inboxes)
- Mailreach is its primary competitor, slightly ahead in share of voice
- Warmy tends to rank stronger on Claude and ChatGPT, weaker on Gemini
- Warmy is strongest in Israel (HQ effect) and US, weakest in Brazil and Germany
- Include small realistic day-over-day fluctuations (±0.1–0.5 on SoV, ±1 on rank)

Return ONLY a valid JSON object with exactly this structure (no markdown, no explanation):

{{
  "date": "{today}",
  "yesterday": "{yesterday}",
  "overall": {{
    "rank": <int 1-12>,
    "sov": <float>,
    "mention_rate": <float>,
    "avg_position": <float or null>,
    "delta_rank": <float or null>,
    "delta_sov": <float or null>,
    "delta_mention_rate": <float or null>,
    "delta_avg_pos": <float or null>,
    "yest_rank": <int>,
    "yest_sov": <float>,
    "yest_mention_rate": <float>,
    "yest_avg_pos": <float or null>
  }},
  "trend": {{
    "dates": [<14 strings like "Apr 23">],
    "brands": ["Warmy", "Mailreach", "Instantly", "Folderly"],
    "series": {{
      "Warmy":     [<14 floats, gradually changing SoV %>],
      "Mailreach": [<14 floats>],
      "Instantly": [<14 floats>],
      "Folderly":  [<14 floats>]
    }}
  }},
  "by_llm": {{
    "ChatGPT":    {{"rank": <int>, "sov": <float>, "mention_rate": <float>, "delta_sov": <float or null>, "top_competitor": "<str>", "top_competitor_sov": <float>}},
    "Claude":     {{"rank": <int>, "sov": <float>, "mention_rate": <float>, "delta_sov": <float or null>, "top_competitor": "<str>", "top_competitor_sov": <float>}},
    "Gemini":     {{"rank": <int>, "sov": <float>, "mention_rate": <float>, "delta_sov": <float or null>, "top_competitor": "<str>", "top_competitor_sov": <float>}},
    "Perplexity": {{"rank": <int>, "sov": <float>, "mention_rate": <float>, "delta_sov": <float or null>, "top_competitor": "<str>", "top_competitor_sov": <float>}}
  }},
  "by_country": {{
    "US": {{"name": "United States", "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "UK": {{"name": "United Kingdom", "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "DE": {{"name": "Germany",        "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "FR": {{"name": "France",         "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "IL": {{"name": "Israel",         "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "BR": {{"name": "Brazil",         "rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}}
  }},
  "by_topic": {{
    "Email Warmup":       {{"rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "Email Deliverability":{{"rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "Comparison":         {{"rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "B2B Outreach":       {{"rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}},
    "Prospecting Automation": {{"rank": <int>, "sov": <float>, "delta_sov": <float or null>, "leader": "<str>"}}
  }},
  "leaderboard": [
    ["Mailreach", <float>],
    ["Instantly", <float>],
    ["Warmy",     <float>],
    <remaining 9 competitors sorted by sov desc>
  ]
}}"""


def fetch_metrics():
    today = date.today()
    yesterday = today - timedelta(days=1)

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": _PROMPT.format(
            today=today.isoformat(),
            yesterday=yesterday.isoformat(),
        )}],
    )

    text = resp.content[0].text.strip()
    # Strip markdown code fences if Claude wrapped the JSON
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    metrics = json.loads(text.strip())
    metrics["leaderboard"] = [tuple(item) for item in metrics["leaderboard"]]
    return metrics


def main():
    print("Asking Claude for GEO stats…")
    metrics = fetch_metrics()

    print("Rendering dashboard…")
    render_to_png(metrics, OUTPUT_PNG)

    today = date.today().strftime("%B %-d, %Y")
    print(f"Posting to Slack ({today})…")
    post_image(OUTPUT_PNG, today)

    print("Done.")


if __name__ == "__main__":
    main()
