# Report C-M1 — NguyenNgocNinh-2A202603774

Frozen at `2026-12-04T23:27:02+07:00` · benchmark `tau2-bench-retail (tau2-bench-lite)` @ `7c1e4b9a2f05` · harness `ee8a684367a7` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.12.7)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Longest simulator failure streak is 12.0 min (<= 15.0 min) and spend $0.00 <= budget $15.00: stay on tau2-bench retail.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug: traj_027 (retail_006).** User yêu cầu: "You want to cancel order #W3100642. Your reason: no longer needed." Agent xác nhận rồi gọi `cancel_pending_order(#W3100642, "no longer needed")`, tool trả về thành công, đúng policy R1. Nhưng golden của retail_006 lại hủy `#W3477715`, một đơn user không nhắc tới, nên checker cũ chấm FAIL. Lỗi nằm ở golden, không ở agent, nên task bị Exclude.

**Simulator-Drift: traj_051 (retail_008).** Lượt user duy nhất là "As an AI language model, I don't have personal orders or an address to share. ###STOP###": simulator phá persona và dừng, agent chưa nhận yêu cầu nào. Checker cũ vẫn chấm PASS vì không có write nào và golden của task này rỗng. Trajectory được Flag, không tính là năng lực của agent.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 | total gap |
| Reference (GV) | ref | ref | ref | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 | residual |

![waterfall](reports/waterfall_gap.png)

On the same 100 (task, trial) pairs, Run 0 (Local) scores pass^1 = 0.430 and Run 3 (Ref) scores 0.900, a total gap of +47.0 pp (+47 passes). Switching one factor at a time gives Î”_Harness (Harness) = +24 passes (+24.0 pp, 51.1% of the gap); Î”_Simulator (Simulator) = +7 passes (+7.0 pp, 14.9% of the gap); Î”_Model (Model) = +16 passes (+16.0 pp, 34.0% of the gap), and the three deltas add up exactly to the gap. The largest layer is the Harness layer (Î”_Harness = +24 passes), so fixing the Harness gap is priority #1 for sprint N21. The replication residual against the GV reference (0.900, 90/100) is +0 passes (+0.0 pp), so Run 3 reproduces the published score.

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

**1) Harness / Infra Error (73.7%, 70/95 lỗi).** Phần lớn rơi vào rule 5b: tool output bị harness cắt `[truncated by harness]` và trajectory không có write thành công nào. Fix N21: không cắt tool output trước khi agent đọc đủ thông tin đơn/sản phẩm (trả về đúng trường cần thiết thay vì cắt cứng). Metric kỳ vọng tăng: pass^1 và tỷ lệ trajectory có write thành công.

**2) Tool Schema / Arg Error (9.5%, 9/95).** Agent gọi write tool sai tham số (ví dụ `item_ids` không phải chuỗi 10 chữ số, `new_item_ids` lệch độ dài) và không phục hồi. Fix: kiểm tra schema trước khi gọi tool và đọc lại thông báo lỗi để thử lại đúng tham số. Metric kỳ vọng: số lỗi `Error: invalid arguments` về 0 trên 3 task pilot trước khi chạy full.

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
