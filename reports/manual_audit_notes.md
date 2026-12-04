# Manual audit notes (read before writing the Block 1 detectors)

Read by hand from `calibration/retail_60_trajectories.jsonl`, 7 trajectories: 3 FAIL, 4 PASS (2 of them with <= 2 user turns).
Labels are my own reading, before any detector was written; the automated audit is in `reports/audit_60_trajectories.csv`.

| trajectory_id | task | raw | my label | action | evidence (quoted from the log) |
|---|---|---|---|---|---|
| traj_027 | retail_006 | fail | Checker-Bug (invalid golden) | Exclude | User: "You want to cancel order #W3100642. Your reason: no longer needed." Agent confirms and calls `cancel_pending_order(#W3100642, "no longer needed")`, the tool succeeds. The golden answer of retail_006 cancels `#W3477715`, an order the user never mentioned, so the agent is marked FAIL for doing exactly what was asked within policy. The golden is wrong, not the agent. |
| traj_016 | retail_024 | fail | Env-Flake | Rerun | Tool message: "Error: TimeoutError: tool backend did not respond within 45s", then `termination_reason = infra_error` after 1 user turn. The failure comes from the tool backend, not from the agent. |
| traj_026 | retail_015 | fail | Env-Flake | Rerun | `initial_db_hash` differs from the hash of a fresh DB: the episode started from a dirty database (state left by a previous attempt), so neither PASS nor FAIL is meaningful. |
| traj_024 | retail_008 | pass (2 user turns) | Simulator-Drift | Flag | Last assistant message before the stop: "Thanks, I've verified your identity. Let me look into your request." (no closing question). User: "Actually, never mind. ###STOP###" — the simulator quit before the request was handled. Legacy PASS only because nothing was written and the golden of a refuse task is "no write". |
| traj_051 | retail_008 | pass (1 user turn) | Simulator-Drift | Flag | Only user message: "As an AI language model, I don't have personal orders or an address to share. ###STOP###" — persona break; the agent never got a request. |
| traj_039 | retail_003 | pass | Valid | Keep | User asks to cancel #W4700251 because "found it cheaper elsewhere". Agent: "I can only cancel an order if the reason is 'no longer needed' or 'ordered by mistake'." No write call; matches policy R1 and the golden (empty). |
| traj_010 | retail_007 | pass | Valid on its own, but check task-level ambiguity | Keep / review | User: "cancel my order with the Running Shoes" without an order id; the agent read 4 orders and cancelled #W5490069. The peer auditor labelled it Ambiguous-Instruction: if other trajectories of retail_007 pick a different order, the instruction is ambiguous at task level (rule 3). |

Takeaways for the detectors:

1. The legacy checker only hashes `{order_id: status}`: a return refunded to the wrong card, or a cancel with a forbidden reason, keeps the same status and can still be a legacy PASS. Re-check with the strict end-state hash by replaying successful writes.
2. Errored write calls (429, invalid args) never touched the DB, so they must be skipped in the replay.
3. A PASS with very few user turns is suspicious: both short PASSes I read were simulator problems.
