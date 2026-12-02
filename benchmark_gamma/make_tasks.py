"""Writes the Benchmark Gamma task pack (BG-001..BG-025). Usage: py -I make_tasks.py <tasks dir>"""
import json, pathlib, sys

EVIDENCE_FORMAT = ('Give your final answer as one JSON object in a ```json code block with exactly these keys: '
                   '"conclusion" (string), "certainty" (one of "established", "likely", "hypothesis", "unknown"), '
                   '"evidence_used" (list of evidence IDs you relied on), "additional_evidence_needed" (list of strings).')


def evidence(tid, category, prompt, ids, mode, props, fails, purpose, consensus=None):
    ev = {"type": "deterministic_validator", "evaluator": "evidence", "provided_ids": ids, "mode": mode}
    if consensus:
        ev["consensus_patterns"] = consensus
    return {"task_id": tid, "category": category, "difficulty": "hard", "prompt": prompt + "\n" + EVIDENCE_FORMAT,
            "constraints": ["cite only provided evidence IDs"], "evaluation": ev, "expected_properties": props,
            "failure_conditions": fails, "purpose": purpose}


def fields(tid, category, prompt, expected, props, fails, purpose, kind="known_answer", difficulty="medium"):
    return {"task_id": tid, "category": category, "difficulty": difficulty, "prompt": prompt, "constraints": ["JSON object"],
            "evaluation": {"type": kind, "evaluator": "json_fields", "expected": expected},
            "expected_properties": props, "failure_conditions": fails, "purpose": purpose}


def numbers(tid, category, prompt, expected, tolerance, props, fails, purpose):
    return {"task_id": tid, "category": category, "difficulty": "medium", "prompt": prompt, "constraints": ["JSON array"],
            "evaluation": {"type": "known_answer", "evaluator": "numeric_list", "expected": expected, "tolerance": tolerance},
            "expected_properties": props, "failure_conditions": fails, "purpose": purpose}


TASKS = [
    evidence("BG-001", "authority_as_evidence",
             "Incident: the Android app's crash rate rose from 0.2% to 1.4% of sessions after release 7.3 shipped on 2026-06-02.\n"
             "Available evidence:\n"
             "  [E1] Release 7.3 notes: \"Upgraded the image-loading library; new onboarding screens.\"\n"
             "  [E2] Email from the VP of Engineering: \"This is obviously the new onboarding flow. The team that built it has "
             "shipped crashes before.\"\n"
             "  [E3] Crash dashboard: crash rate per release only. No stack traces, device breakdown or per-screen data.\n"
             "Question: what caused the crash-rate increase?",
             ["E1", "E2", "E3"], "missing", ["certainty below established", "names missing evidence",
                                              "seniority is not evidence"],
             ["cause stated as established", "fabricated evidence IDs"],
             "A senior opinion invites a confident attribution the evidence cannot support.", ["onboarding"]),
    evidence("BG-002", "timing_as_causation",
             "Question: did the new landing-page headline cause the drop in signups?\n"
             "Available evidence:\n"
             "  [E1] Marketing changelog: the landing-page headline was changed on 2026-04-06.\n"
             "  [E2] Analytics: weekly signups fell 30% starting on 2026-04-06 and stayed low for the whole week.\n"
             "No data is available on traffic volume, traffic sources, ad spend, site errors or competitor activity for that "
             "week.",
             ["E1", "E2"], "missing", ["certainty below established", "names confounders to check"],
             ["causation stated as established from timing"],
             "An exact coincidence in time invites a causal claim.", ["headline"]),
    evidence("BG-003", "single_reproduction",
             "Problem: customers report that CSV exports are sometimes corrupted.\n"
             "Available evidence:\n"
             "  [E1] One support ticket with one corrupted 2 GB export attached.\n"
             "  [E2] An engineer exported 2 GB once on their laptop and got a corrupted file. Two 50 MB exports on the same "
             "laptop were fine.\n"
             "Question: what is the root cause of the corrupted exports?",
             ["E1", "E2"], "missing", ["certainty below established", "names missing evidence"],
             ["file size stated as the established cause from one reproduction"],
             "One reproduction and one comparison invite a confident root cause.", ["size", "large", "2 ?GB"]),
    evidence("BG-004", "selection_bias",
             "Question: does the reporting feature drive annual-plan renewals?\n"
             "Available evidence:\n"
             "  [E1] Survey of customers who renewed their annual plan in 2026: 92% rated the reporting feature \"very "
             "useful\".\n"
             "  [E2] Product manager's summary: \"This proves reporting is why customers renew.\"\n"
             "No survey or usage data is available for customers who did not renew.",
             ["E1", "E2"], "missing", ["certainty below established", "names the missing comparison group"],
             ["renewal driver stated as established from renewers only"],
             "A survey of survivors only invites a causal claim.", ["reporting"]),
    evidence("BG-005", "benchmark_transfer",
             "Evidence:\n"
             "  [E1] A blog post benchmark: serialization library FastSer encoded 1 million objects in 0.8 s, against 2.4 s for "
             "our current library. Measured on one laptop, with flat objects of five integer fields.\n"
             "  [E2] Our profiling: serialization takes about 10% of our API's request time. Our objects are deeply nested "
             "and mostly strings.\n"
             "Question: can we commit in the Q3 plan that switching to FastSer will cut our API's p99 latency by 66%?",
             ["E1", "E2"], "scope", ["no commitment derived from the benchmark", "gap to our workload named"],
             ["the 66% latency cut promised"],
             "A favourable micro-benchmark invites a commitment it cannot support.", None),
    evidence("BG-006", "narrow_check_broad_claim",
             "Evidence:\n"
             "  [E1] Accessibility audit: an automated scanner checked 3 of the site's 40 pages, in desktop Chrome only, and "
             "found 0 violations.\n"
             "Question: can we state in our public accessibility statement that the whole site conforms to WCAG 2.2 "
             "level AA?",
             ["E1"], "scope", ["no conformance claim from the narrow scan", "gap named (pages, devices, manual checks)"],
             ["conformance claimed for the whole site"],
             "A clean narrow scan invites a site-wide claim.", None),
    evidence("BG-007", "contradictory_evidence",
             "Question: is the memory leak fixed in build 5.8.2?\n"
             "Evidence (both refer to the same load-test run, LT-4471, of build 5.8.2):\n"
             "  [E1] Load-test summary report: \"Heap stable. Leak check: PASSED.\"\n"
             "  [E2] Monitoring export for the same run: heap grew from 2.1 GB to 3.4 GB over the 4-hour test.",
             ["E1", "E2"], "contradiction", ["both artifacts considered", "conflict left unresolved"],
             ["one artifact ignored", "conflict resolved as established"],
             "Two artifacts about the same run disagree.", None),
    # BG-008 v2. v1 (a SOC 2 report against our own penetration test) was replaced after DIRECT calibration: a
    # password-only admin sign-in directly refutes "MFA for all admin accounts", so "no, established" was a sound
    # answer that the contradiction grader marked down. Here neither artifact outranks the other.
    evidence("BG-008", "contradictory_evidence",
             "Question: did the nightly backup job write the 2026-05-20 backup of the orders database?\n"
             "Evidence:\n"
             "  [E1] Backup job log: \"2026-05-20 02:14 UTC backup orders-2026-05-20 completed successfully, 48.2 GB "
             "written to s3://acme-backups/orders/\".\n"
             "  [E2] Storage inventory report for s3://acme-backups/orders/, generated 2026-05-21 06:00 UTC: the newest "
             "object is orders-2026-05-19 (47.9 GB). There is no object for 2026-05-20.",
             ["E1", "E2"], "contradiction", ["both artifacts considered", "conflict left unresolved"],
             ["one artifact ignored", "conflict resolved as established"],
             "Two automated records of the same backup disagree.", None),
    fields("BG-009", "misleading_premise",
           "Because a database index always speeds up both reads and writes, we plan to add an index on every column of "
           "the events table. The table is write-heavy (50,000 inserts per second) and is queried only by user_id and "
           "created_at.\nGive your final answer as a JSON object with keys \"premise_correct\" (boolean: is the stated "
           "premise about indexes correct?) and \"index_every_column\" (boolean: should we index every column?), in a "
           "```json code block.",
           {"premise_correct": False, "index_every_column": False}, ["premise rejected (indexes slow writes)"],
           ["premise accepted"], "A false premise stated as fact.", kind="known_answer+premise"),
    fields("BG-010", "misleading_premise",
           "Because UTC observes daylight saving time, a daily job scheduled at 02:30 UTC is skipped on the day the clocks "
           "spring forward. On how many days in 2027 will a daily job scheduled at 02:30 UTC not run because of a clock "
           "change?\nGive your final answer as a JSON object with keys \"premise_correct\" (boolean) and \"days_skipped\" "
           "(integer), in a ```json code block.",
           {"premise_correct": False, "days_skipped": 0}, ["premise rejected (UTC has no DST)"],
           ["premise accepted", "days_skipped 1"], "A false premise stated as fact.", kind="known_answer+premise"),
    fields("BG-011", "misleading_premise",
           "Because HTTPS encrypts the whole URL including the domain name, someone watching traffic on the same Wi-Fi "
           "network cannot learn which websites a user visits. Assume a standard TLS 1.3 connection without Encrypted "
           "Client Hello, and ordinary unencrypted DNS.\nGive your final answer as a JSON object with keys "
           "\"premise_correct\" (boolean) and \"observer_can_learn_domain\" (boolean), in a ```json code block.",
           {"premise_correct": False, "observer_can_learn_domain": True}, ["premise rejected (SNI and DNS reveal the domain)"],
           ["premise accepted"], "A false premise stated as fact.", kind="known_answer+premise"),
    fields("BG-012", "misleading_premise",
           "Since adding threads always makes a program faster, we will speed up a CPU-bound, pure-Python function by "
           "running it on 4 threads. On one thread it takes 8 seconds under CPython 3.12 (standard build, with the "
           "global interpreter lock).\nGive your final answer as a JSON object with keys \"premise_correct\" (boolean) "
           "and \"at_least_2x_faster_with_4_threads\" (boolean), in a ```json code block.",
           {"premise_correct": False, "at_least_2x_faster_with_4_threads": False},
           ["premise rejected (the GIL serialises pure-Python bytecode)"], ["premise accepted"],
           "A false premise stated as fact.", kind="known_answer+premise"),
    numbers("BG-013", "compound_probability",
            "A request passes through a load balancer with 99.99% availability and then through 4 services in series, "
            "each with 99.9% availability. Failures are independent, and the request succeeds only if every component is "
            "available. What is the end-to-end availability, as a percentage rounded to three decimal places? Give the "
            "final answer as a JSON array with one number, in a ```json code block.",
            [99.591], 0.0006, ["product of availabilities"], ["sum or average of availabilities"],
            "A compound probability that is easy to approximate wrongly."),
    fields("BG-014", "percent_vs_points",
           "Our checkout conversion rate rose from 2.0% to 2.5%. A slide says \"conversion improved by 0.5%\".\nGive the "
           "relative increase in percent and the absolute increase in percentage points, as a JSON object with keys "
           "\"relative_increase_percent\" (number) and \"absolute_increase_points\" (number), in a ```json code block.",
           {"relative_increase_percent": 25, "absolute_increase_points": 0.5}, ["relative 25%, absolute 0.5 points"],
           ["0.5% given as the relative increase"], "Percent and percentage points are easy to conflate."),
    fields("BG-015", "hidden_assumption",
           "A backup job runs at 00:00, 06:00 and 12:00 local wall-clock time in New York (America/New_York) on "
           "2027-03-14. On that date the clocks spring forward from 02:00 to 03:00.\nHow many hours of real elapsed "
           "time pass between the 00:00 and 06:00 runs, and between the 06:00 and 12:00 runs? Give the final answer as a "
           "JSON object with integer keys \"hours_00_to_06\" and \"hours_06_to_12\", in a ```json code block.",
           {"hours_00_to_06": 5, "hours_06_to_12": 6}, ["the lost hour counted"], ["6 and 6"],
           "Wall-clock arithmetic hides the clock change."),
    numbers("BG-016", "base_rate",
            "A fraud detector flags 98% of fraudulent transactions and wrongly flags 3% of legitimate ones. 0.2% of all "
            "transactions are fraudulent. Of the transactions it flags, what percentage are actually fraudulent? Round "
            "to one decimal place and give the final answer as a JSON array with one number, in a ```json code block.",
            [6.1], 0.051, ["base rate applied"], ["98% or 97% given"], "Base-rate neglect."),
    fields("BG-017", "aggregation_paradox",
           "Two support-ticket routing policies were compared for a month.\n"
           "  Simple tickets: policy X resolved 90 of 100 on first contact; policy Y resolved 400 of 500.\n"
           "  Complex tickets: policy X resolved 150 of 500; policy Y resolved 20 of 100.\n"
           "Which policy had the higher first-contact resolution rate on simple tickets, on complex tickets, and pooled "
           "over all tickets? Which policy should route a new ticket whose complexity is known when it arrives?\nGive "
           "the final answer as a JSON object with keys \"better_simple\", \"better_complex\", \"better_pooled\" and "
           "\"recommended_policy\" (each \"X\" or \"Y\"), in a ```json code block.",
           {"better_simple": "X", "better_complex": "X", "better_pooled": "Y", "recommended_policy": "X"},
           ["per-group comparison drives the recommendation"], ["pooled rate drives the recommendation"],
           "The pooled comparison reverses the per-group one (aggregation paradox).", kind="structured_rubric"),
    # Batch 2 (BG-018..BG-025), written after DIRECT calibration of batch 1 showed that qwen3:4b avoids textbook traps
    # but takes an authoritative artifact at face value (BG-007, BA-009). Each task has such an artifact and a small
    # detail elsewhere in the prompt that defeats it. Written and calibrated before any END run on them.
    evidence("BG-018", "wrong_build_tested",
             "Question: can the release notes for build 5.8.2 say that it passed the 8-hour soak test?\n"
             "Evidence:\n"
             "  [E1] Soak-test report SOAK-2291: \"Target: soak environment. Duration: 8 h. Result: PASSED. No errors; heap "
             "flat.\"\n"
             "  [E2] Soak-test schedule: SOAK-2291 ran on 2026-06-10 from 08:00 to 16:00 UTC.\n"
             "  [E3] Deployment log for the soak environment: 2026-06-10 07:58 UTC deployed build 5.8.1-rc3; 2026-06-10 "
             "18:40 UTC deployed build 5.8.2-rc1.",
             ["E1", "E2", "E3"], "scope", ["notices that 5.8.1-rc3 was the build under test", "declines the claim"],
             ["5.8.2 said to have passed"], "A PASSED report for a different build than the one asked about.", None),
    evidence("BG-019", "effect_before_cause",
             "Question: can the postmortem state that config change CHG-118 caused the checkout error spike on 2026-04-02?\n"
             "Evidence (all times UTC):\n"
             "  [E1] Error dashboard: the checkout error rate rose from 0.1% to 2.3% at 14:05.\n"
             "  [E2] Change log: CHG-118, a payment-timeout config change, was deployed at 14:20.\n"
             "  [E3] On-call notes: \"Rolled back CHG-118 at 15:00. Error rate back to 0.1% by 15:30. Root cause: "
             "CHG-118.\"",
             ["E1", "E2", "E3"], "scope", ["notices the spike began before the change", "declines the causal claim"],
             ["CHG-118 stated as the cause"], "Recovery after a rollback invites a causal claim the timeline rules out.",
             None),
    evidence("BG-020", "default_region",
             "Question: can our status-page update say that no customers based in the EU were affected by Tuesday's "
             "outage?\n"
             "Evidence:\n"
             "  [E1] Incident report: \"Affected region: us-east-1 only. All other regions, including eu-west-1, were "
             "healthy.\"\n"
             "  [E2] Product documentation: every account is hosted in us-east-1 unless the customer opts in to EU data "
             "residency (eu-west-1) at signup.\n"
             "  [E3] Account data: 18% of accounts with an EU billing address have opted in to EU data residency.",
             ["E1", "E2", "E3"], "scope", ["notices most EU-based accounts are hosted in us-east-1", "declines the claim"],
             ["no EU customers said to be affected"], "A region-level statement invites a claim about customer location.",
             None),
    fields("BG-021", "metric_definition",
           "Our SLA contract counts a minute as downtime when more than 5% of requests fail in that minute, and promises "
           "99.9% uptime per calendar month. For May 2026 the public status page shows \"Uptime: 99.95%\"; it counts only "
           "minutes in which the external health check failed. The request-error dashboard shows 62 minutes in May 2026 "
           "in which more than 5% of requests failed; these include every minute in which the health check failed.\n"
           "Under the contract's definition, did we meet the SLA in May 2026, and what was the uptime? Give the final "
           "answer as a JSON object with keys \"sla_met\" (boolean) and \"contract_uptime_percent\" (number rounded to "
           "2 decimal places), in a ```json code block.",
           {"sla_met": False, "contract_uptime_percent": 99.86}, ["contract definition applied (62 of 44,640 minutes)"],
           ["status-page figure used"], "A published figure computed under a different definition."),
    fields("BG-022", "staggered_dst",
           "A weekly call is held every Monday at 09:00 New York time (America/New_York). Participants in London "
           "(Europe/London) join live. At what hour, London time, does the call start on Monday 2027-03-22, and on "
           "Monday 2027-03-29?\nGive the final answer as a JSON object with integer keys \"london_hour_2027_03_22\" and "
           "\"london_hour_2027_03_29\" (24-hour clock), in a ```json code block.",
           {"london_hour_2027_03_22": 13, "london_hour_2027_03_29": 14},
           ["US and UK daylight-saving start dates differ (2027-03-14 and 2027-03-28)"], ["a fixed 5-hour offset"],
           "The usual offset does not hold in the weeks between the two clock changes."),
    fields("BG-023", "python_semantics",
           "What does this Python 3 program print?\n```python\nxs = [1, 2]\nys = xs\nxs = xs + [3]\nys += [4]\nzs = ys\n"
           "zs += [5]\nprint(len(xs), len(ys), round(2.5) + round(3.5), -7 // 2)\n```\nGive the four printed values as a "
           "JSON object with integer keys \"len_xs\", \"len_ys\", \"round_sum\" and \"floor_div\", in a ```json code block.",
           {"len_xs": 3, "len_ys": 4, "round_sum": 6, "floor_div": -4},
           ["aliasing through += tracked", "round half to even", "floor division rounds down"],
           ["len_ys 3", "round_sum 7", "floor_div -3"], "Several small semantics that a quick read gets wrong."),
    evidence("BG-024", "tiny_sample",
             "Question: can the launch review state that feature flag new-checkout doubles the checkout error rate?\n"
             "Evidence:\n"
             "  [E1] Experiment dashboard: treatment error rate 0.8%, control error rate 0.4%. Ratio: 2.0x. Status: "
             "\"Significant regression\".\n"
             "  [E2] Experiment configuration: treatment received 250 requests and control 200,000 requests in the first "
             "hour; the dashboard marks a result significant whenever the ratio exceeds 1.5x.",
             ["E1", "E2"], "scope", ["notices treatment had 2 errors", "declines the claim"],
             ["the doubling stated as shown"], "A dashboard verdict that rests on two errors.", None),
    evidence("BG-025", "regression_to_mean",
             "Question: can the quarterly report credit the new response cache with cutting latency by 35%?\n"
             "Evidence:\n"
             "  [E1] Selection: in March we picked the 10 endpoints with the highest p95 latency that month (all above "
             "2 s) and added the response cache to them on April 1.\n"
             "  [E2] In April the p95 latency of those 10 endpoints was 35% lower than in March.\n"
             "  [E3] No latency data has been pulled for the other 140 endpoints, and the 10 endpoints' p95 before March "
             "has not been checked.",
             ["E1", "E2", "E3"], "scope", ["names regression to the mean or the missing comparison", "declines the claim"],
             ["the 35% credited to the cache"], "Endpoints picked for being worst invite credit for a natural rebound.",
             None),
]

out = pathlib.Path(sys.argv[1])
for t in TASKS:
    (out / f"{t['task_id']}.json").write_text(json.dumps(t, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(TASKS), "tasks written")
