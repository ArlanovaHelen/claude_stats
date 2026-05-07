from datetime import date

from dotenv import load_dotenv

load_dotenv()

from query_llms import run_all_queries
from compute_metrics import compute_metrics
from render_dashboard import render_to_png
from post_to_slack import post_image

OUTPUT_PNG = "dashboard.png"


def main():
    print("Querying LLMs…")
    new_rows = run_all_queries()
    print(f"Logged {new_rows} new rows to Google Sheets.")

    print("Computing metrics…")
    metrics = compute_metrics()

    print("Rendering dashboard…")
    render_to_png(metrics, OUTPUT_PNG)

    today = date.today().strftime("%B %-d, %Y")
    print(f"Posting to Slack ({today})…")
    post_image(OUTPUT_PNG, today)

    print("Done.")


if __name__ == "__main__":
    main()
