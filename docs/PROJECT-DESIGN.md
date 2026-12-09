# Coincidence Bench design

## 功能模块

| Module | Responsibility | Public output | Core | Tests |
| --- | --- | --- | --- | --- |
| M1 Pulse | Physical event identities and legal time ranges | Capture and original-source record | `coincidence/pulse` | `tests/test_capture.py` |
| M2 Compute | Calculate pairs and summarize signed lags | MatchEngine and Pair | `coincidence/compute` | `tests/test_compute.py` |
| M3 Journal | Persist capture, proposals and actual adoption | Archive, inspection and catalog | `coincidence/journal` | `tests/test_archive.py` |
| M4 Wire | Read and route correctly framed instrument requests | CLI and transcript inspection | `coincidence/wire` | `tests/test_wire.py` |

## Boundary coverage

| Case | Input | Implementation | Test |
| --- | --- | --- | --- |
| TRAP-09 | Two independent receiver events share the highest allowed tick | `coincidence/pulse/capture.py` | `tests/test_capture.py::TestCapture::test_coordinates_fit_signed_sixty_four_bit_range` |
| TRAP-14 | Exact eligible gate at the terminal tick with an ineligible neighbor | `coincidence/compute/native.py` | `tests/test_compute.py::TestCalculation::test_measurements_exactly_at_gate_are_eligible` |
| TRAP-35 | Reopen an already adopted receipt and repeat it | `coincidence/journal/archive.py` | `tests/test_archive.py::TestArchive::test_cold_open_keeps_actual_receipt_and_replay` |
| TRAP-42 | Extra frame bytes leave another valid request behind | `coincidence/wire/codec.py` | `tests/test_wire.py::TestWire::test_oversized_request_drains_only_to_next_newline` |
