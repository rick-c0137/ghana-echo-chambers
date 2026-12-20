# Echo chambers in Ghana's political X (Twitter) networks, 2020 and 2024

Code and summary outputs for the MSc Data Science thesis of Francis Aboraa Sarbeng
(University of Ghana, Department of Computer Science, 2026), supervised by Dr Alvin Prince Kwabena Ansah.

## Environment
Python 3.13.7 on Windows 11. Install the pinned packages with:

    pip install -r requirements.txt

Every community-detection step uses a fixed random seed of 42
(`random_state=42` for Louvain, `seed=42` for Leiden, base seed 42 for subsampling,
with draw i using seed 42 + i).

## Data
* **2020:** Gueuwou (2023), https://github.com/ShesterG/Stance-Detection-Ghana-2020-Elections
  (file `All_Tweets_Ghana_2020_Elections_L.csv`, 99,356 tweets).
* **2024:** collected with the twitterapi.io API (11 hashtags, 1 Oct - 31 Dec 2024).
  Full tweet content is not redistributed; `data/tweet_ids_2024.txt` lists the 14,030 unique
  tweet IDs for reference. The original collection script targets the retired service.
  To extend an existing corpus, run `twitterapi_topup_2024.py` in its data folder with
  `BLIPBIRD_API_KEY` set. It overrides `TWITTERAPI_IO_KEY` for that script only.
  Search is billed on returned records, including duplicates. `--max-new` limits
  additions to the corpus, not the bill. A new search may yield a different sample.

## Pipeline (run from one folder holding the scripts and data files)
| Step | Script | Output |
|---|---|---|
| 2020 preprocessing | `build_network.py` | `ghana_2020_processed.csv`, `mention_edges.json` |
| 2020 networks and Louvain | `community_detection.py` | `community_summary.csv` (Q = 0.5641, 487 communities) |
| 2020 metrics and figures | `compute_metrics.py`, `visualize_results.py` | `full_metrics.*`, Figures 4.1-4.5 |
| 2024 collection | `twitterapi_scrape.py`, `twitterapi_topup_2024.py`, `audit_merged_2024.py` | merged 2024 JSON (14,030 tweets) |
| 2024 network and Louvain | `build_network_2024.py` | `community_summary_2024.csv` (Q = 0.8184, 290 communities) |
| 2024 figures | `visualize_2024.py` | 2024 figures |
| Cross-election comparison | `cross_election_comparison.py` | Figures 5.1-5.3 |
| Size robustness | `subsampling_robustness.py --csv ghana_2020_processed.csv --target 14030 --iterations 100 --seed 42` | `subsampling_results_2020.json` |
| Algorithm robustness | `leiden_robustness.py` | `leiden_results.json` |

`data/` holds the summary outputs reported in the thesis.
